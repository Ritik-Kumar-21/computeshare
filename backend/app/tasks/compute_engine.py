"""Bounded, deterministic distributed computation engine for ComputeShare.

Strictly executes ONLY predefined mathematical and numerical workloads.
Never executes arbitrary user code or shell commands.
"""

import os

# Keep BLAS single-threaded per worker process so multi-worker scaling is genuine
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")

import hashlib
import json
import math
import time
from typing import Any, Dict, List, Tuple

import numpy as np


SUPPORTED_TASK_TYPES = (
    "summation",
    "prime_count",
    "matrix_multiply",
    "numerical_simulation",
)

MOD_PRIME = 1_000_000_007


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), default=str)


def compute_checksum(data: Any) -> str:
    return hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()


def normalize_and_validate_parameters(task_type: str, raw_params: Dict[str, Any]) -> Tuple[Dict[str, Any], float]:
    """Validate task parameters within strict safety bounds and return (normalized_params, complexity_score)."""
    if task_type not in SUPPORTED_TASK_TYPES:
        raise ValueError(f"Unsupported task type: {task_type}")

    params = dict(raw_params or {})

    if task_type == "summation":
        start = int(params.get("start", 1))
        end = int(params.get("end", 5_000_000))
        power = int(params.get("power", 2))
        if start < 1 or start > 100_000_000:
            raise ValueError("summation.start must be between 1 and 100,000,000")
        if end < start or end > 100_000_000:
            raise ValueError("summation.end must be >= start and <= 100,000,000")
        if end - start + 1 > 50_000_000:
            raise ValueError("summation range cannot exceed 50,000,000 elements")
        if power < 1 or power > 4:
            raise ValueError("summation.power must be between 1 and 4")
        normalized = {"start": start, "end": end, "power": power}
        complexity = max(0.5, ((end - start + 1) * power) / 2_000_000.0)
        return normalized, round(complexity, 3)

    if task_type == "prime_count":
        start = int(params.get("start", 1))
        end = int(params.get("end", 2_500_000))
        if start < 1 or start > 20_000_000:
            raise ValueError("prime_count.start must be between 1 and 20,000,000")
        if end < start or end > 20_000_000:
            raise ValueError("prime_count.end must be >= start and <= 20,000,000")
        if end - start + 1 > 20_000_000:
            raise ValueError("prime_count range cannot exceed 20,000,000")
        normalized = {"start": start, "end": end}
        complexity = max(0.5, (end - start + 1) / 1_000_000.0)
        return normalized, round(complexity, 3)

    if task_type == "matrix_multiply":
        # Support either small explicit custom matrices (size <= 24) or deterministic seeded up to 512
        if "matrix_a" in params and "matrix_b" in params:
            mat_a = params["matrix_a"]
            mat_b = params["matrix_b"]
            if not isinstance(mat_a, list) or not isinstance(mat_b, list):
                raise ValueError("matrix_a and matrix_b must be 2D lists")
            size = len(mat_a)
            if size < 2 or size > 24 or len(mat_b) != size:
                raise ValueError("Explicit matrix dimensions must be square between 2x2 and 24x24")
            for row in mat_a + mat_b:
                if not isinstance(row, list) or len(row) != size:
                    raise ValueError("Explicit matrices must be square")
                for val in row:
                    num = float(val)
                    if not math.isfinite(num) or abs(num) > 1e6:
                        raise ValueError("Matrix elements must be finite and within [-1e6, 1e6]")
            normalized = {
                "mode": "explicit",
                "size": size,
                "rounds": 1,
                "matrix_a": [[float(x) for x in r] for r in mat_a],
                "matrix_b": [[float(x) for x in r] for r in mat_b],
            }
            complexity = max(0.5, (size ** 3) / 100_000.0)
            return normalized, round(complexity, 3)

        size = int(params.get("size", 220))
        seed_a = int(params.get("seed_a", 42))
        seed_b = int(params.get("seed_b", 1337))
        rounds = int(params.get("rounds", 3))
        if size < 16 or size > 512:
            raise ValueError("matrix_multiply.size must be between 16 and 512")
        if rounds < 1 or rounds > 8:
            raise ValueError("matrix_multiply.rounds must be between 1 and 8")
        if abs(seed_a) > 1_000_000_000 or abs(seed_b) > 1_000_000_000:
            raise ValueError("Matrix seeds must be within +/- 1e9")
        normalized = {
            "mode": "seeded",
            "size": size,
            "seed_a": seed_a,
            "seed_b": seed_b,
            "rounds": rounds,
        }
        complexity = max(0.5, ((size ** 3) * rounds) / 10_000_000.0)
        return normalized, round(complexity, 3)

    if task_type == "numerical_simulation":
        sim_type = str(params.get("simulation_type", "monte_carlo_pi"))
        if sim_type not in ("monte_carlo_pi", "integral_approximation"):
            raise ValueError("simulation_type must be 'monte_carlo_pi' or 'integral_approximation'")
        iterations = int(params.get("iterations", 12_000_000))
        seed = int(params.get("seed", 2026))
        if iterations < 10_000 or iterations > 80_000_000:
            raise ValueError("numerical_simulation.iterations must be between 10,000 and 80,000,000")
        if abs(seed) > 1_000_000_000:
            raise ValueError("seed must be within +/- 1e9")

        normalized: Dict[str, Any] = {
            "simulation_type": sim_type,
            "iterations": iterations,
            "seed": seed,
        }
        if sim_type == "integral_approximation":
            a = float(params.get("a", 0.0))
            b = float(params.get("b", 10.0))
            if not (math.isfinite(a) and math.isfinite(b)) or b <= a or (b - a) > 1000.0:
                raise ValueError("Integration bounds must satisfy -inf < a < b and (b - a) <= 1000")
            normalized["a"] = a
            normalized["b"] = b

        complexity = max(0.5, iterations / 5_000_000.0)
        return normalized, round(complexity, 3)

    raise ValueError(f"Unsupported task type: {task_type}")


def choose_chunk_count(task_type: str, params: Dict[str, Any], active_workers: int, requested: int | None = None) -> int:
    """Select an appropriate chunk count considering parallelism and communication overhead."""
    if requested is not None:
        base = max(1, min(64, int(requested)))
    else:
        target_workers = max(1, active_workers)
        base = min(32, max(4, target_workers * 3))

    if task_type == "summation":
        span = params["end"] - params["start"] + 1
        return min(base, span)
    if task_type == "prime_count":
        span = params["end"] - params["start"] + 1
        return min(base, max(1, span // 100))
    if task_type == "matrix_multiply":
        return min(base, params["size"])
    if task_type == "numerical_simulation":
        return min(base, max(1, params["iterations"] // 1_000))
    return base


def build_task_chunks(task_type: str, params: Dict[str, Any], num_chunks: int) -> List[Dict[str, Any]]:
    """Decompose a validated computational task into independent chunk payloads."""
    chunks: List[Dict[str, Any]] = []

    if task_type == "summation":
        start, end, power = params["start"], params["end"], params["power"]
        total = end - start + 1
        actual_chunks = min(num_chunks, total)
        base_size, rem = divmod(total, actual_chunks)
        cur = start
        for idx in range(actual_chunks):
            size = base_size + (1 if idx < rem else 0)
            c_end = cur + size - 1
            chunks.append({
                "chunk_index": idx,
                "task_type": task_type,
                "start": cur,
                "end": c_end,
                "power": power,
                "estimated_cost": round(size * power / 1_000_000.0, 4),
            })
            cur = c_end + 1
        return chunks

    if task_type == "prime_count":
        start, end = params["start"], params["end"]
        total = end - start + 1
        actual_chunks = min(num_chunks, max(1, total))
        base_size, rem = divmod(total, actual_chunks)
        cur = start
        for idx in range(actual_chunks):
            size = base_size + (1 if idx < rem else 0)
            c_end = cur + size - 1
            chunks.append({
                "chunk_index": idx,
                "task_type": task_type,
                "start": cur,
                "end": c_end,
                "estimated_cost": round(size / 500_000.0, 4),
            })
            cur = c_end + 1
        return chunks

    if task_type == "matrix_multiply":
        size = params["size"]
        actual_chunks = min(num_chunks, size)
        base_rows, rem = divmod(size, actual_chunks)
        row_cur = 0
        for idx in range(actual_chunks):
            rows = base_rows + (1 if idx < rem else 0)
            row_end = row_cur + rows
            payload: Dict[str, Any] = {
                "chunk_index": idx,
                "task_type": task_type,
                "mode": params["mode"],
                "size": size,
                "row_start": row_cur,
                "row_end": row_end,
                "rounds": params.get("rounds", 1),
                "estimated_cost": round((rows * (size ** 2) * params.get("rounds", 1)) / 2_000_000.0, 4),
            }
            if params["mode"] == "explicit":
                payload["matrix_a_rows"] = params["matrix_a"][row_cur:row_end]
                payload["matrix_b"] = params["matrix_b"]
            else:
                payload["seed_a"] = params["seed_a"]
                payload["seed_b"] = params["seed_b"]
            chunks.append(payload)
            row_cur = row_end
        return chunks

    if task_type == "numerical_simulation":
        sim_type = params["simulation_type"]
        total_iter = params["iterations"]
        actual_chunks = min(num_chunks, total_iter)
        base_iter, rem = divmod(total_iter, actual_chunks)
        if sim_type == "monte_carlo_pi":
            for idx in range(actual_chunks):
                iters = base_iter + (1 if idx < rem else 0)
                chunks.append({
                    "chunk_index": idx,
                    "task_type": task_type,
                    "simulation_type": sim_type,
                    "iterations": iters,
                    "chunk_seed": params["seed"] + idx * 10007,
                    "estimated_cost": round(iters / 2_000_000.0, 4),
                })
        else:
            a, b = params["a"], params["b"]
            step_h = (b - a) / total_iter
            cur_step = 0
            for idx in range(actual_chunks):
                iters = base_iter + (1 if idx < rem else 0)
                sub_a = a + cur_step * step_h
                sub_b = a + (cur_step + iters) * step_h
                chunks.append({
                    "chunk_index": idx,
                    "task_type": task_type,
                    "simulation_type": sim_type,
                    "a": sub_a,
                    "b": sub_b,
                    "iterations": iters,
                    "estimated_cost": round(iters / 2_000_000.0, 4),
                })
                cur_step += iters
        return chunks

    raise ValueError(f"Unsupported task type: {task_type}")


# ---------------------------------------------------------------------------
# Deterministic Core Handlers (Mirrored identically in worker/task_handlers.py)
# ---------------------------------------------------------------------------


def _run_summation_chunk(payload: Dict[str, Any]) -> Dict[str, Any]:
    start = int(payload["start"])
    end = int(payload["end"])
    power = int(payload["power"])

    total_sum = 0
    if power == 1:
        # Chunked Python range summation to exercise genuine CPU compute cleanly
        block = 250_000
        for s in range(start, end + 1, block):
            e = min(end, s + block - 1)
            total_sum += sum(range(s, e + 1))
    elif power == 2:
        total_sum = sum(i * i for i in range(start, end + 1))
    elif power == 3:
        total_sum = sum(i * i * i for i in range(start, end + 1))
    else:
        total_sum = sum((i * i) * (i * i) for i in range(start, end + 1))

    return {
        "chunk_index": int(payload["chunk_index"]),
        "start": start,
        "end": end,
        "power": power,
        "elements_processed": end - start + 1,
        "partial_sum_str": str(total_sum),
        "partial_sum_mod": total_sum % MOD_PRIME,
    }


def _sieve_base_primes(limit: int) -> List[int]:
    if limit < 2:
        return []
    is_prime = bytearray([1]) * (limit + 1)
    is_prime[0] = 0
    is_prime[1] = 0
    for p in range(2, int(math.isqrt(limit)) + 1):
        if is_prime[p]:
            start = p * p
            is_prime[start : limit + 1 : p] = bytearray(((limit - start) // p) + 1)
    return [i for i in range(2, limit + 1) if is_prime[i]]


def _run_prime_count_chunk(payload: Dict[str, Any]) -> Dict[str, Any]:
    start = max(2, int(payload["start"]))
    end = int(payload["end"])
    if end < 2 or end < start:
        return {
            "chunk_index": int(payload["chunk_index"]),
            "start": int(payload["start"]),
            "end": end,
            "prime_count": 0,
            "prime_sum_mod": 0,
            "largest_prime": None,
            "numbers_checked": max(0, end - int(payload["start"]) + 1),
        }

    base_primes = _sieve_base_primes(math.isqrt(end))
    seg_size = 500_000
    total_count = 0
    prime_sum_mod = 0
    largest_prime = None

    for low in range(start, end + 1, seg_size):
        high = min(end, low + seg_size - 1)
        length = high - low + 1
        mark = bytearray([1]) * length
        for p in base_primes:
            first = ((low + p - 1) // p) * p
            if first < p * p:
                first = p * p
            if first <= high:
                count_zeros = ((high - first) // p) + 1
                mark[first - low : high - low + 1 : p] = bytearray(count_zeros)

        for idx, flag in enumerate(mark):
            if flag:
                val = low + idx
                total_count += 1
                prime_sum_mod = (prime_sum_mod + val) % MOD_PRIME
                largest_prime = val

    return {
        "chunk_index": int(payload["chunk_index"]),
        "start": int(payload["start"]),
        "end": end,
        "prime_count": total_count,
        "prime_sum_mod": prime_sum_mod,
        "largest_prime": largest_prime,
        "numbers_checked": end - int(payload["start"]) + 1,
    }


def _generate_seeded_matrix(size: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.uniform(-1.0, 1.0, size=(size, size))


def _run_matrix_chunk(payload: Dict[str, Any]) -> Dict[str, Any]:
    mode = payload["mode"]
    size = int(payload["size"])
    row_start = int(payload["row_start"])
    row_end = int(payload["row_end"])
    rounds = int(payload.get("rounds", 1))

    if mode == "explicit":
        a_slice = np.array(payload["matrix_a_rows"], dtype=np.float64)
        b_mat = np.array(payload["matrix_b"], dtype=np.float64)
        c_slice = a_slice @ b_mat
    else:
        a_full = _generate_seeded_matrix(size, int(payload["seed_a"]))
        b_full = _generate_seeded_matrix(size, int(payload["seed_b"]))
        a_slice = a_full[row_start:row_end, :]
        c_slice = np.zeros((row_end - row_start, size), dtype=np.float64)
        for r in range(1, rounds + 1):
            b_shifted = b_full if r == 1 else (b_full + (0.01 * r) * b_full.T)
            c_slice += (1.0 / r) * (a_slice @ b_shifted)

    frobenius_sq = float(np.sum(c_slice * c_slice))
    element_sum = float(np.sum(c_slice))

    trace_partial = 0.0
    for local_i, global_i in enumerate(range(row_start, row_end)):
        if global_i < size:
            trace_partial += float(c_slice[local_i, global_i])

    quantized = np.round(c_slice, 6).tobytes()
    row_digest = hashlib.sha256(quantized).hexdigest()

    out: Dict[str, Any] = {
        "chunk_index": int(payload["chunk_index"]),
        "row_start": row_start,
        "row_end": row_end,
        "rows_computed": row_end - row_start,
        "frobenius_norm_sq": round(frobenius_sq, 8),
        "element_sum": round(element_sum, 8),
        "trace_partial": round(trace_partial, 8),
        "row_digest": row_digest,
    }
    if mode == "explicit":
        out["result_rows"] = np.round(c_slice, 6).tolist()
    elif row_start == 0:
        out["preview_top_left"] = np.round(c_slice[: min(4, row_end), : min(4, size)], 4).tolist()
    return out


def _run_simulation_chunk(payload: Dict[str, Any]) -> Dict[str, Any]:
    sim_type = payload["simulation_type"]
    iterations = int(payload["iterations"])

    if sim_type == "monte_carlo_pi":
        chunk_seed = int(payload["chunk_seed"])
        rng = np.random.default_rng(chunk_seed)
        batch_size = 250_000
        hits = 0
        remaining = iterations
        while remaining > 0:
            cur = min(batch_size, remaining)
            xy = rng.random((cur, 2))
            hits += int(np.count_nonzero((xy[:, 0] * xy[:, 0] + xy[:, 1] * xy[:, 1]) <= 1.0))
            remaining -= cur
        return {
            "chunk_index": int(payload["chunk_index"]),
            "simulation_type": sim_type,
            "samples": iterations,
            "hits": hits,
            "pi_estimate": round(4.0 * hits / iterations, 8),
        }

    # Midpoint numerical integration of f(x) = sin(x)*exp(-0.05*x) + 0.25*cos(2*x)
    a = float(payload["a"])
    b = float(payload["b"])
    h = (b - a) / iterations
    batch_size = 500_000
    integral_sum = 0.0
    start_idx = 0
    while start_idx < iterations:
        cur = min(batch_size, iterations - start_idx)
        idx_arr = np.arange(start_idx, start_idx + cur, dtype=np.float64) + 0.5
        xs = a + idx_arr * h
        vals = np.sin(xs) * np.exp(-0.05 * xs) + 0.25 * np.cos(2.0 * xs)
        integral_sum += float(np.sum(vals) * h)
        start_idx += cur

    return {
        "chunk_index": int(payload["chunk_index"]),
        "simulation_type": sim_type,
        "samples": iterations,
        "a": a,
        "b": b,
        "integral_value": round(integral_sum, 10),
    }


def execute_chunk_locally(task_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Execute one bounded task chunk deterministically on the local CPU."""
    if task_type == "summation":
        return _run_summation_chunk(payload)
    if task_type == "prime_count":
        return _run_prime_count_chunk(payload)
    if task_type == "matrix_multiply":
        return _run_matrix_chunk(payload)
    if task_type == "numerical_simulation":
        return _run_simulation_chunk(payload)
    raise ValueError(f"Unsupported task type: {task_type}")


def aggregate_task_results(
    task_type: str,
    params: Dict[str, Any],
    chunk_results: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Combine verified chunk results into a deterministic final task output."""
    ordered = sorted(chunk_results, key=lambda r: int(r.get("chunk_index", 0)))

    if task_type == "summation":
        total = sum(int(r["partial_sum_str"]) for r in ordered)
        elements = sum(int(r["elements_processed"]) for r in ordered)
        summary = {
            "task_type": task_type,
            "start": params["start"],
            "end": params["end"],
            "power": params["power"],
            "elements_processed": elements,
            "exact_sum_str": str(total),
            "approximate_sum": float(total),
            "sum_mod_1e9_7": total % MOD_PRIME,
        }
        summary["result_checksum"] = compute_checksum(summary)
        return summary

    if task_type == "prime_count":
        total_primes = sum(int(r["prime_count"]) for r in ordered)
        sum_mod = sum(int(r["prime_sum_mod"]) for r in ordered) % MOD_PRIME
        largest_candidates = [r["largest_prime"] for r in ordered if r.get("largest_prime") is not None]
        largest_prime = max(largest_candidates) if largest_candidates else None
        checked = sum(int(r["numbers_checked"]) for r in ordered)
        summary = {
            "task_type": task_type,
            "start": params["start"],
            "end": params["end"],
            "numbers_checked": checked,
            "prime_count": total_primes,
            "prime_sum_mod_1e9_7": sum_mod,
            "largest_prime": largest_prime,
        }
        summary["result_checksum"] = compute_checksum(summary)
        return summary

    if task_type == "matrix_multiply":
        frob_sq = sum(float(r["frobenius_norm_sq"]) for r in ordered)
        elem_sum = sum(float(r["element_sum"]) for r in ordered)
        trace = sum(float(r["trace_partial"]) for r in ordered)
        digest_chain = "".join(str(r["row_digest"]) for r in ordered)
        combined_digest = hashlib.sha256(digest_chain.encode("utf-8")).hexdigest()

        summary: Dict[str, Any] = {
            "task_type": task_type,
            "mode": params["mode"],
            "size": params["size"],
            "rounds": params.get("rounds", 1),
            "frobenius_norm": round(math.sqrt(max(0.0, frob_sq)), 6),
            "trace": round(trace, 6),
            "element_sum": round(elem_sum, 6),
            "matrix_digest": combined_digest,
        }
        if params["mode"] == "explicit":
            full_matrix: List[List[float]] = []
            for r in ordered:
                full_matrix.extend(r.get("result_rows", []))
            summary["result_matrix"] = full_matrix
        else:
            first_preview = next((r.get("preview_top_left") for r in ordered if r.get("preview_top_left")), None)
            if first_preview:
                summary["preview_top_left"] = first_preview
        summary["result_checksum"] = compute_checksum(summary)
        return summary

    if task_type == "numerical_simulation":
        sim_type = params["simulation_type"]
        total_samples = sum(int(r["samples"]) for r in ordered)
        if sim_type == "monte_carlo_pi":
            total_hits = sum(int(r["hits"]) for r in ordered)
            pi_est = 4.0 * total_hits / max(1, total_samples)
            summary = {
                "task_type": task_type,
                "simulation_type": sim_type,
                "total_samples": total_samples,
                "total_hits": total_hits,
                "estimated_pi": round(pi_est, 8),
                "absolute_error": round(abs(pi_est - math.pi), 8),
            }
        else:
            integral = sum(float(r["integral_value"]) for r in ordered)
            summary = {
                "task_type": task_type,
                "simulation_type": sim_type,
                "a": params["a"],
                "b": params["b"],
                "total_steps": total_samples,
                "integral_value": round(integral, 8),
            }
        summary["result_checksum"] = compute_checksum(summary)
        return summary

    raise ValueError(f"Unsupported task type: {task_type}")


def execute_single_device_task(
    task_type: str,
    raw_params: Dict[str, Any],
    num_chunks: int = 8,
) -> Tuple[Dict[str, Any], float]:
    """Execute the full task sequentially on a single device using the exact same chunking math."""
    normalized, _ = normalize_and_validate_parameters(task_type, raw_params)
    chunks = build_task_chunks(task_type, normalized, num_chunks)
    t0 = time.perf_counter()
    results = [execute_chunk_locally(task_type, ch) for ch in chunks]
    final_result = aggregate_task_results(task_type, normalized, results)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return final_result, round(elapsed_ms, 3)


def validate_chunk_result_structure(
    task_type: str,
    payload: Dict[str, Any],
    result: Dict[str, Any],
) -> Tuple[bool, str]:
    """Validate result fields, types, finiteness, and domain invariants for a chunk."""
    if not isinstance(result, dict):
        return False, "Result payload is not a JSON object"
    if int(result.get("chunk_index", -1)) != int(payload.get("chunk_index", -2)):
        return False, "chunk_index mismatch in submitted result"

    if task_type == "summation":
        try:
            val = int(result["partial_sum_str"])
            mod_val = int(result["partial_sum_mod"])
            elems = int(result["elements_processed"])
        except (KeyError, TypeError, ValueError):
            return False, "Missing or invalid summation result fields"
        expected_elems = int(payload["end"]) - int(payload["start"]) + 1
        if elems != expected_elems or val < 0 or (val % MOD_PRIME) != mod_val:
            return False, "Summation domain invariant check failed"
        return True, "Valid summation result structure"

    if task_type == "prime_count":
        try:
            cnt = int(result["prime_count"])
            smod = int(result["prime_sum_mod"])
            checked = int(result["numbers_checked"])
        except (KeyError, TypeError, ValueError):
            return False, "Missing or invalid prime_count result fields"
        expected = int(payload["end"]) - int(payload["start"]) + 1
        if checked != expected or cnt < 0 or cnt > expected or smod < 0 or smod >= MOD_PRIME:
            return False, "Prime count bounds check failed"
        return True, "Valid prime_count result structure"

    if task_type == "matrix_multiply":
        try:
            rows = int(result["rows_computed"])
            frob = float(result["frobenius_norm_sq"])
            esum = float(result["element_sum"])
            tr = float(result["trace_partial"])
            digest = str(result["row_digest"])
        except (KeyError, TypeError, ValueError):
            return False, "Missing or invalid matrix_multiply result fields"
        expected_rows = int(payload["row_end"]) - int(payload["row_start"])
        if rows != expected_rows or frob < 0 or not all(math.isfinite(x) for x in (frob, esum, tr)):
            return False, "Matrix chunk bounds or finiteness check failed"
        if len(digest) != 64:
            return False, "Invalid row_digest length"
        return True, "Valid matrix_multiply result structure"

    if task_type == "numerical_simulation":
        sim_type = payload["simulation_type"]
        try:
            samples = int(result["samples"])
        except (KeyError, TypeError, ValueError):
            return False, "Missing sample count"
        if samples != int(payload["iterations"]):
            return False, "Sample count mismatch"
        if sim_type == "monte_carlo_pi":
            try:
                hits = int(result["hits"])
                pi_est = float(result["pi_estimate"])
            except (KeyError, TypeError, ValueError):
                return False, "Missing monte_carlo_pi fields"
            if hits < 0 or hits > samples or not math.isfinite(pi_est):
                return False, "Monte Carlo hits out of bounds"
        else:
            try:
                ival = float(result["integral_value"])
            except (KeyError, TypeError, ValueError):
                return False, "Missing integral_value"
            if not math.isfinite(ival):
                return False, "Integral value is non-finite"
        return True, "Valid numerical_simulation result structure"

    return False, f"Unknown task type {task_type}"
