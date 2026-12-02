"""Standalone bounded task execution handlers for the ComputeShare worker agent.

Strictly supports predefined, validated mathematical/numerical workloads only.
Never executes arbitrary uploaded code or shell commands.
"""

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")

import hashlib
import math
from typing import Any, Dict, List

import numpy as np


MOD_PRIME = 1_000_000_007


def _run_summation_chunk(payload: Dict[str, Any]) -> Dict[str, Any]:
    start = int(payload["start"])
    end = int(payload["end"])
    power = int(payload["power"])

    total_sum = 0
    if power == 1:
        block = 250_000
        for s in range(start, end + 1, block):
            e = min(end, s + block - 1)
            total_sum += sum(range(s, e + 1))
    elif power == 2:
        total_sum = sum(i * i for i in range(start, end + 1))
    elif power == 3:
        total_sum = sum(i * i * i for i in range(start, end + 1))
    elif power == 4:
        total_sum = sum((i * i) * (i * i) for i in range(start, end + 1))
    else:
        raise ValueError(f"Unsupported summation power: {power}")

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


def execute_authorized_chunk(task_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch a chunk strictly to one of the supported predefined handlers."""
    if task_type == "summation":
        return _run_summation_chunk(payload)
    if task_type == "prime_count":
        return _run_prime_count_chunk(payload)
    if task_type == "matrix_multiply":
        return _run_matrix_chunk(payload)
    if task_type == "numerical_simulation":
        return _run_simulation_chunk(payload)
    raise ValueError(f"Rejected unsupported task_type: {task_type}")
