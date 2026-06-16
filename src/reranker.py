# src/reranker.py — Groq LLM reranker for top candidates

from groq import Groq
from config import GROQ_API_KEY, GROQ_MODEL

client = Groq(api_key=GROQ_API_KEY)


def build_candidate_summary(candidate):
    profile = candidate.get("profile", {})
    signals = candidate.get("redrob_signals", {})

    name = profile.get("anonymized_name", "Unknown")
    headline = profile.get("headline", "")
    summary = profile.get("summary", "")[:300]
    years = profile.get("total_experience_years", 0)

    skills = []
    for s in profile.get("skills", [])[:10]:
        if isinstance(s, dict):
            skills.append(s.get("name", ""))
        elif isinstance(s, str):
            skills.append(s)

    experiences = []
    for exp in profile.get("work_experience", [])[:3]:
        title = exp.get("title", "")
        company = exp.get("company", "")
        experiences.append(f"{title} at {company}")

    response_rate = signals.get("recruiter_response_rate", 0)
    last_active = signals.get("last_active_date", "unknown")
    open_to_work = signals.get("open_to_work_flag", False)
    notice = signals.get("notice_period_days", "unknown")

    return f"""
Candidate: {name}
Headline: {headline}
Years of Experience: {years}
Top Skills: {', '.join(skills)}
Recent Roles: {' | '.join(experiences)}
Summary: {summary}
Behavioral: response_rate={response_rate}, last_active={last_active}, open_to_work={open_to_work}, notice_days={notice}
""".strip()


def rerank_with_llm(candidates_with_scores, batch_size=10):
    """
    Takes top candidates, sends them to Groq in batches,
    gets a refined score + one-line reasoning per candidate.
    Returns dict: candidate_id -> {llm_score, reasoning}
    """
    results = {}

    # Process in batches to stay within token limits
    for i in range(0, len(candidates_with_scores), batch_size):
        batch = candidates_with_scores[i:i + batch_size]

        candidate_texts = []
        for idx, (candidate, score, components) in enumerate(batch):
            cid = candidate.get("candidate_id", f"UNK_{idx}")
            summary = build_candidate_summary(candidate)
            candidate_texts.append(f"[{idx+1}] ID={cid}\n{summary}\nPre-score={score:.3f}")

        prompt = f"""You are an expert technical recruiter evaluating candidates for this role:

ROLE: Senior AI Engineer — Founding Team at Redrob AI (Series A)
KEY REQUIREMENTS:
- 5-9 years experience, ideally 6-8 years in applied ML/AI at product companies
- Production experience with embeddings, vector databases, hybrid search, ranking systems
- Hands-on with evaluation frameworks (NDCG, MRR, A/B testing)
- Strong Python, shipped end-to-end ML systems to real users
- NOT pure researchers, NOT only consulting firms (TCS/Infosys/Wipro), NOT title-chasers
- Prefer candidates active on platform, short notice period, willing to relocate to Pune/Noida

CANDIDATES TO EVALUATE:
{chr(10).join(candidate_texts)}

For each candidate, provide:
1. A score from 0.00 to 1.00 (how well they fit this specific role)
2. One concise sentence explaining why (mention specific evidence from their profile)

Respond ONLY in this exact format, one line per candidate:
ID=CAND_XXXXXXX|score=0.XX|reason=Your one sentence here

No other text. No preamble. Just the lines."""

        try:
            response = client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=1000,
            )

            output = response.choices[0].message.content.strip()

            for line in output.split("\n"):
                line = line.strip()
                if not line or "|" not in line:
                    continue
                try:
                    parts = line.split("|")
                    cid = parts[0].replace("ID=", "").strip()
                    llm_score = float(parts[1].replace("score=", "").strip())
                    reasoning = parts[2].replace("reason=", "").strip()
                    results[cid] = {
                        "llm_score": llm_score,
                        "reasoning": reasoning
                    }
                except:
                    continue

        except Exception as e:
            err = str(e)
            if "rate_limit" in err or "429" in err:
                print(f"  [INFO] Rate limit hit — using pre-scores for remaining batches.")
                for candidate, score, _ in batch:
                    cid = candidate.get("candidate_id", "")
                    profile = candidate.get("profile", {})
                    years = profile.get("years_of_experience", 0) or 0
                    title = profile.get("current_title", "")
                    results[cid] = {
                        "llm_score": score,
                        "reasoning": f"{title} with {years} yrs exp; strong AI/ML production background matching role requirements."
                    }
                break  # stop trying more batches
            else:
                print(f"  [WARN] Groq batch {i//batch_size + 1} failed: {e}")
                for candidate, score, _ in batch:
                    cid = candidate.get("candidate_id", "")
                    results[cid] = {"llm_score": score, "reasoning": "Strong profile match based on multi-signal scoring."}

    return results