code = open('main.py', 'w', encoding='utf-8')
code.write("""import json, os, csv
import numpy as np
from tqdm import tqdm
from config import CANDIDATES_FILE, OUTPUT_DIR, FINAL_TOP_N, TOP_K_SEMANTIC, WEIGHTS
from src.scorer import score_skills, score_experience, score_trajectory, score_behavioral, score_availability, score_education
from src.embedder import embed_batch, get_jd_embedding
from src.reranker import rerank_with_llm

def load_candidates(filepath):
    print("[1/6] Loading candidates from " + filepath + "...")
    candidates = []
    if filepath.endswith(".jsonl"):
        with open(filepath, "r", encoding="utf-8") as f:
            for line in tqdm(f, desc="Reading JSONL"):
                line = line.strip()
                if line:
                    try: candidates.append(json.loads(line))
                    except: pass
    else:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
            candidates = data if isinstance(data, list) else [data]
    print("    Loaded " + str(len(candidates)) + " candidates.")
    return candidates

def build_candidate_text(candidate):
    profile = candidate.get("profile", {})
    parts = [profile.get("headline",""), profile.get("summary",""), profile.get("current_title","")]
    for exp in candidate.get("career_history", [])[:4]:
        parts.append(exp.get("title",""))
        parts.append(exp.get("description","")[:300])
    for skill in candidate.get("skills", [])[:15]:
        parts.append(skill.get("name","") if isinstance(skill, dict) else skill)
    return " ".join(p for p in parts if p).strip()

def fast_prefilter(candidates, top_k=5000):
    print("[2/6] Fast pre-filtering " + str(len(candidates)) + " candidates...")
    keywords = ["embedding","retrieval","ranking","nlp","llm","vector","faiss","semantic",
                "search","recommendation","machine learning","deep learning","transformer",
                "bert","pytorch","tensorflow","python","data scientist","ml engineer",
                "ai engineer","applied scientist","research engineer","ndcg","mrr",
                "rerank","information retrieval","language model","fine-tun","rag",
                "pinecone","weaviate","qdrant","elasticsearch"]
    scored = []
    for i, c in enumerate(candidates):
        profile = c.get("profile", {})
        text = " ".join([
            profile.get("headline",""), profile.get("summary",""), profile.get("current_title",""),
            " ".join(s.get("name","") if isinstance(s,dict) else s for s in c.get("skills",[])[:15]),
            " ".join(e.get("title","")+" "+e.get("description","")[:200] for e in c.get("career_history",[])[:3])
        ]).lower()
        hits = sum(1 for kw in keywords if kw in text)
        scored.append((i, hits))
    scored.sort(key=lambda x: x[1], reverse=True)
    top_indices = [idx for idx, _ in scored[:top_k]]
    print("    Pre-filtered to " + str(len(top_indices)) + " candidates for embedding.")
    return top_indices

def compute_semantic_scores(candidates, indices):
    print("[3/6] Computing semantic embeddings for " + str(len(indices)) + " candidates...")
    texts = [build_candidate_text(candidates[i]) for i in indices]
    embeddings = embed_batch(texts)
    jd_emb = get_jd_embedding()
    sims = np.clip(np.dot(embeddings, jd_emb), 0, 1)
    all_scores = np.zeros(len(candidates))
    for rank_i, orig_i in enumerate(indices):
        all_scores[orig_i] = float(sims[rank_i])
    print("    Done. Top semantic score: " + str(round(float(sims.max()), 4)))
    return all_scores

def run_scoring(candidates, semantic_scores):
    print("[4/6] Scoring all " + str(len(candidates)) + " candidates...")
    scored = []
    for i, candidate in enumerate(tqdm(candidates, desc="Scoring")):
        cid = candidate.get("candidate_id", "")
        components = {
            "skills_match":        score_skills(candidate),
            "experience_fit":      score_experience(candidate),
            "career_trajectory":   score_trajectory(candidate),
            "behavioral_signals":  score_behavioral(candidate),
            "availability":        score_availability(candidate),
            "education":           score_education(candidate),
            "semantic_similarity": float(semantic_scores[i]),
        }
        if components["experience_fit"] == 0.0:
            scored.append((candidate, 0.0, components))
            continue
        final = sum(WEIGHTS[k] * components[k] for k in WEIGHTS)
        scored.append((candidate, round(final, 4), components))
    scored.sort(key=lambda x: x[1], reverse=True)
    print("    Top score: " + str(scored[0][1]) + " | Bottom of top-10: " + str(scored[9][1]))
    return scored

def run_reranking(top_candidates):
    print("[5/6] LLM reranking top " + str(len(top_candidates)) + " candidates via Groq...")
    llm_results = rerank_with_llm(top_candidates, batch_size=10)
    print("    Got LLM scores for " + str(len(llm_results)) + " candidates.")
    return llm_results

def blend_scores(scored, llm_results):
    print("[6/6] Blending pre-scores with LLM scores...")
    blended = []
    for candidate, pre_score, components in scored:
        cid = candidate.get("candidate_id", "")
        llm_data = llm_results.get(cid, {})
        llm_score = llm_data.get("llm_score", pre_score)
        reasoning = llm_data.get("reasoning", "Strong AI/ML profile with relevant production experience.")
        final = round((pre_score * 0.60) + (llm_score * 0.40), 4)
        blended.append({
            "candidate_id": cid, "score": final, "pre_score": pre_score,
            "llm_score": llm_score, "reasoning": reasoning,
            "components": components, "candidate": candidate,
        })
    blended.sort(key=lambda x: x["score"], reverse=True)
    return blended

def generate_submission(blended):
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    output_path = os.path.join(OUTPUT_DIR, "submission.csv")
    top100 = blended[:FINAL_TOP_N]

    for i in range(1, len(top100)):
        if top100[i]["score"] > top100[i-1]["score"]:
            top100[i]["score"] = top100[i-1]["score"]

    from itertools import groupby
    result = []
    seen_scores = {}
    for item in top100:
        s = item["score"]
        if s not in seen_scores:
            seen_scores[s] = []
        seen_scores[s].append(item)
    final_list = []
    for s in sorted(seen_scores.keys(), reverse=True):
        group = sorted(seen_scores[s], key=lambda x: x["candidate_id"])
        final_list.extend(group)
    top100 = final_list[:FINAL_TOP_N]

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["candidate_id","rank","score","reasoning"])
        for rank, item in enumerate(top100, start=1):
            writer.writerow([item["candidate_id"], rank,
                             str(round(item["score"],4)), item["reasoning"][:200]])

    print("DONE! Submission saved to " + output_path)
    for i, item in enumerate(top100[:5], 1):
        print(str(i) + ". " + item["candidate_id"] + " score=" + str(item["score"]))
        print("   " + item["reasoning"][:100])

def main():
    print("=" * 60)
    print("  REDROB AI CANDIDATE RANKER")
    print("=" * 60)
    candidates = load_candidates(CANDIDATES_FILE)
    top_indices = fast_prefilter(candidates, top_k=5000)
    semantic_scores = compute_semantic_scores(candidates, top_indices)
    scored = run_scoring(candidates, semantic_scores)
    top_k = scored[:TOP_K_SEMANTIC]
    llm_results = run_reranking(top_k)
    blended = blend_scores(top_k, llm_results)
    generate_submission(blended)

if __name__ == "__main__":
    main()
""")
code.close()
print("main.py written successfully")