# main.py — Single entry point for the entire pipeline

import json
import os
import csv
from tqdm import tqdm

from config import (
    CANDIDATES_FILE, OUTPUT_DIR, FINAL_TOP_N, TOP_K_SEMANTIC, WEIGHTS
)
from src.scorer import score_candidate
from src.reranker import rerank_with_llm


def load_candidates(filepath):
    print(f"[1/5] Loading candidates from {filepath}...")
    candidates = []

    if filepath.endswith(".jsonl"):
        with open(filepath, "r", encoding="utf-8") as f:
            for line in tqdm(f, desc="Reading JSONL"):
                line = line.strip()
                if line:
                    try:
                        candidates.append(json.loads(line))
                    except:
                        pass
    else:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
            candidates = data if isinstance(data, list) else [data]

    print(f"    Loaded {len(candidates)} candidates.")
    return candidates


def run_scoring(candidates):
    print(f"[2/5] Scoring all {len(candidates)} candidates...")
    scored = []

    for candidate in tqdm(candidates, desc="Scoring"):
        cid = candidate.get("candidate_id", "")
        final_score, components = score_candidate(candidate)
        scored.append((candidate, final_score, components))

    # Sort by score descending
    scored.sort(key=lambda x: x[1], reverse=True)
    print(f"    Top score: {scored[0][1]:.4f} | Bottom of top-10: {scored[9][1]:.4f}")
    return scored


def run_reranking(top_candidates):
    print(f"[3/5] LLM reranking top {len(top_candidates)} candidates via Groq...")
    llm_results = rerank_with_llm(top_candidates, batch_size=10)
    print(f"    Got LLM scores for {len(llm_results)} candidates.")
    return llm_results


def blend_scores(scored, llm_results):
    print("[4/5] Blending pre-scores with LLM scores...")
    blended = []

    for candidate, pre_score, components in scored:
        cid = candidate.get("candidate_id", "")
        llm_data = llm_results.get(cid, {})
        llm_score = llm_data.get("llm_score", pre_score)
        reasoning = llm_data.get("reasoning", "Strong profile match based on multi-signal scoring.")

        # Blend: 60% pre-score (objective signals), 40% LLM (holistic judgment)
        final = round((pre_score * 0.60) + (llm_score * 0.40), 4)

        blended.append({
            "candidate_id": cid,
            "score": final,
            "pre_score": pre_score,
            "llm_score": llm_score,
            "reasoning": reasoning,
            "candidate": candidate,
        })

    blended.sort(key=lambda x: x["score"], reverse=True)
    return blended


def generate_submission(blended):
    print(f"[5/5] Generating submission CSV...")
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    output_path = os.path.join(OUTPUT_DIR, "submission.csv")

    # Ensure scores are non-increasing
    top100 = blended[:FINAL_TOP_N]
    for i in range(1, len(top100)):
        if top100[i]["score"] > top100[i-1]["score"]:
            top100[i]["score"] = top100[i-1]["score"]

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["candidate_id", "rank", "score", "reasoning"])

        for rank, item in enumerate(top100, start=1):
            cid = item["candidate_id"]
            score = item["score"]
            reasoning = item["reasoning"][:200]  # validator limit
            writer.writerow([cid, rank, f"{score:.4f}", reasoning])

    print(f"\n✅ Submission saved to {output_path}")
    print(f"   Total candidates ranked: {len(top100)}")
    print(f"\nTop 5 candidates:")
    for i, item in enumerate(top100[:5], 1):
        print(f"  {i}. {item['candidate_id']} — score={item['score']:.4f}")
        print(f"     {item['reasoning'][:100]}")


def main():
    print("=" * 60)
    print("  REDROB AI CANDIDATE RANKER")
    print("=" * 60)

    # Load
    candidates = load_candidates(CANDIDATES_FILE)

    # Score all
    scored = run_scoring(candidates)

    # Take top K for LLM reranking
    top_k = scored[:TOP_K_SEMANTIC]

    # LLM rerank
    llm_results = run_reranking(top_k)

    # Blend scores
    blended = blend_scores(top_k, llm_results)

    # Generate output
    generate_submission(blended)


if __name__ == "__main__":
    main()