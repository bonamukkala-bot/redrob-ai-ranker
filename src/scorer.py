# src/scorer.py — Multi-signal scoring engine (corrected field paths)

from datetime import datetime
from src.embedder import score_semantic_similarity
from config import (
    JD_REQUIRED_SKILLS, JD_NICE_TO_HAVE_SKILLS, JD_DISQUALIFIERS,
    TARGET_EXPERIENCE_MIN, TARGET_EXPERIENCE_MAX,
    WEIGHTS, BEHAVIORAL_WEIGHTS
)

TODAY = datetime.today()


def safe_get(d, *keys, default=None):
    for k in keys:
        if not isinstance(d, dict):
            return default
        d = d.get(k, default)
        if d is None:
            return default
    return d

# ── ANTI KEYWORD STUFFING DETECTOR ───────────────────────────────────────────

def detect_keyword_stuffing(candidate):
    """
    Catches candidates who LIST AI skills but have ZERO AI work in their actual jobs.
    Returns a penalty multiplier: 1.0 = no stuffing, 0.0 = pure stuffing.
    """
    # Collect listed skill names
    listed_ai_skills = set()
    ai_keywords = ["embedding", "llm", "nlp", "faiss", "vector", "retrieval",
                   "ranking", "transformer", "bert", "semantic", "rag",
                   "fine-tun", "pytorch", "tensorflow", "recommendation",
                   "machine learning", "deep learning", "language model"]

    for s in candidate.get("skills", []):
        name = s.get("name", "").lower() if isinstance(s, dict) else s.lower()
        if any(kw in name for kw in ai_keywords):
            listed_ai_skills.add(name)

    # If no AI skills listed at all — no stuffing possible
    if not listed_ai_skills:
        return 1.0

    # Check how many of those skills actually appear in job descriptions
    career_text = " ".join(
        e.get("description", "").lower() + " " + e.get("title", "").lower()
        for e in candidate.get("career_history", [])
    )

    profile = candidate.get("profile", {})
    career_text += " " + profile.get("summary", "").lower()
    career_text += " " + profile.get("headline", "").lower()

    # Count how many listed AI skills appear in actual work
    verified = sum(1 for skill in listed_ai_skills
                   if any(kw in career_text for kw in skill.split()))

    if len(listed_ai_skills) == 0:
        return 1.0

    verification_rate = verified / len(listed_ai_skills)

    # Heavy penalty if someone lists 5+ AI skills but none appear in their work
    if len(listed_ai_skills) >= 5 and verification_rate < 0.2:
        return 0.3   # severe stuffing penalty
    elif len(listed_ai_skills) >= 3 and verification_rate < 0.3:
        return 0.6   # moderate stuffing penalty
    elif verification_rate < 0.5:
        return 0.85  # mild penalty
    else:
        return 1.0   # no penalty
# ── CAREER ARC ANALYZER ───────────────────────────────────────────────────────

def score_career_arc(candidate):
    """
    Scores whether someone is growing INTO AI or away from it.
    Rewards upward AI trajectory. Penalizes regression or stagnation.
    """
    career = candidate.get("career_history", [])
    if not career:
        return 0.3

    ai_role_keywords = [
        "ml", "machine learning", "ai", "data scientist", "nlp",
        "research", "applied scientist", "ranking", "retrieval",
        "recommendation", "embedding", "llm", "deep learning"
    ]

    senior_keywords = [
        "senior", "lead", "principal", "staff", "head",
        "director", "architect", "vp", "founding"
    ]

    # Score each role by AI relevance and seniority
    # career_history is newest first
    role_scores = []
    for exp in career:
        title = exp.get("title", "").lower()
        desc = exp.get("description", "").lower()
        combined = title + " " + desc

        ai_score = sum(1 for kw in ai_role_keywords if kw in combined)
        senior_score = sum(1 for kw in senior_keywords if kw in title)
        role_scores.append((ai_score, senior_score))

    if not role_scores:
        return 0.3

    # Check if AI relevance is INCREASING over time
    # (newest role = index 0, oldest = last index)
    if len(role_scores) >= 2:
        recent_ai = sum(s[0] for s in role_scores[:2]) / 2
        older_ai = sum(s[0] for s in role_scores[-2:]) / 2

        if recent_ai > older_ai:
            trajectory_bonus = 0.2   # growing into AI
        elif recent_ai == older_ai:
            trajectory_bonus = 0.1   # stable AI career
        else:
            trajectory_bonus = -0.1  # moving away from AI
    else:
        trajectory_bonus = 0.0

    # Score current role heavily
    current_ai = role_scores[0][0]
    current_senior = role_scores[0][1]

    ai_base = min(current_ai / 5.0, 1.0)
    senior_base = min(current_senior / 2.0, 1.0)

    # Recency bonus — are they doing AI RIGHT NOW?
    current_exp = career[0]
    is_current = current_exp.get("is_current", False)
    recency_bonus = 0.1 if is_current else 0.0

    arc_score = (ai_base * 0.5) + (senior_base * 0.3) + trajectory_bonus + recency_bonus
    return min(max(arc_score, 0.0), 1.0)
# ── RECENCY WEIGHTED EXPERIENCE ───────────────────────────────────────────────

def score_recency_weighted_skills(candidate):
    """
    Recent AI experience worth more than old AI experience.
    Someone doing RAG/LLMs in 2024 beats someone who did word2vec in 2018.
    """
    career = candidate.get("career_history", [])
    if not career:
        return 0.3

    modern_ai_keywords = [
        "rag", "llm", "large language model", "gpt", "embedding",
        "vector database", "faiss", "pinecone", "weaviate", "qdrant",
        "semantic search", "retrieval augmented", "fine-tun", "lora",
        "transformer", "bert", "sentence-transformer", "rerank",
        "langchain", "llamaindex", "openai", "anthropic", "huggingface"
    ]

    classic_ai_keywords = [
        "machine learning", "deep learning", "neural network", "nlp",
        "recommendation", "ranking", "classification", "regression",
        "random forest", "xgboost", "scikit", "tensorflow", "pytorch",
        "word2vec", "glove", "lstm", "cnn", "rnn"
    ]

    total_score = 0.0
    total_weight = 0.0

    for exp in career:
        desc = exp.get("description", "").lower()
        title = exp.get("title", "").lower()
        combined = desc + " " + title

        # Calculate time-based weight
        # More recent = higher weight
        is_current = exp.get("is_current", False)
        duration = exp.get("duration_months", 12) or 12

        try:
            end_date = exp.get("end_date", "") or str(TODAY.year)
            end_year = int(str(end_date)[:4])
            years_ago = TODAY.year - end_year
        except:
            years_ago = 3

        # Recency multiplier: current role = 1.0, 1yr ago = 0.8, 3yr ago = 0.5
        if is_current:
            recency_weight = 1.0
        elif years_ago <= 1:
            recency_weight = 0.85
        elif years_ago <= 2:
            recency_weight = 0.70
        elif years_ago <= 3:
            recency_weight = 0.55
        else:
            recency_weight = 0.35

        # Score the role's AI content
        modern_hits = sum(1 for kw in modern_ai_keywords if kw in combined)
        classic_hits = sum(1 for kw in classic_ai_keywords if kw in combined)

        # Modern AI worth more than classic AI
        role_ai_score = min((modern_hits * 0.15) + (classic_hits * 0.08), 1.0)

        # Weight by recency and duration
        duration_weight = min(duration / 24.0, 1.0)
        weight = recency_weight * (0.6 + 0.4 * duration_weight)

        total_score += role_ai_score * weight
        total_weight += weight

    if total_weight == 0:
        return 0.3

    final = total_score / total_weight
    return min(max(final, 0.0), 1.0)
# ── 1. SKILLS MATCH ──────────────────────────────────────────────────────────

def score_skills(candidate):
    profile = candidate.get("profile", {})

    # Skills are at TOP LEVEL
    skill_sources = []
    for s in candidate.get("skills", []):
        if isinstance(s, dict):
            skill_sources.append(s.get("name", "").lower())
        elif isinstance(s, str):
            skill_sources.append(s.lower())

    # Career history descriptions at TOP LEVEL
    for exp in candidate.get("career_history", []):
        skill_sources.append(exp.get("description", "").lower())
        skill_sources.append(exp.get("title", "").lower())

    skill_sources.append(profile.get("summary", "").lower())
    skill_sources.append(profile.get("headline", "").lower())
    skill_sources.append(profile.get("current_title", "").lower())

    all_text = " ".join(skill_sources)

    required_hits = sum(1 for s in JD_REQUIRED_SKILLS if s.lower() in all_text)
    nice_hits = sum(1 for s in JD_NICE_TO_HAVE_SKILLS if s.lower() in all_text)

    required_score = required_hits / len(JD_REQUIRED_SKILLS)
    nice_score = nice_hits / len(JD_NICE_TO_HAVE_SKILLS)

    # Skill proficiency bonus — advanced skills worth more
    proficiency_bonus = 0
    ai_keywords = ["embedding", "retrieval", "ranking", "nlp", "llm", "ml",
                   "python", "faiss", "vector", "transformer", "search"]
    for s in candidate.get("skills", []):
        if isinstance(s, dict):
            name = s.get("name", "").lower()
            prof = s.get("proficiency", "").lower()
            if any(k in name for k in ai_keywords):
                if prof == "expert":
                    proficiency_bonus += 0.03
                elif prof == "advanced":
                    proficiency_bonus += 0.02

    # Assessment scores from redrob signals
    assessments = safe_get(candidate, "redrob_signals",
                           "skill_assessment_scores", default={})
    ai_assessments = [v for k, v in assessments.items()
                      if any(s in k.lower() for s in
                             ["python", "ml", "nlp", "embedding", "retrieval"])]
    assessment_bonus = (sum(ai_assessments) / len(ai_assessments) / 100) \
        if ai_assessments else 0

    raw = (required_score * 0.60) + (nice_score * 0.15) + \
          (min(proficiency_bonus, 0.15)) + (assessment_bonus * 0.10)
    return min(raw, 1.0)


# ── 2. EXPERIENCE FIT ─────────────────────────────────────────────────────────

def score_experience(candidate):
    profile = candidate.get("profile", {})

    # Correct field name
    years = profile.get("years_of_experience", 0) or 0

    # Check disqualifiers across all text
    all_text = " ".join([
        profile.get("headline", ""),
        profile.get("summary", ""),
        profile.get("current_title", ""),
        profile.get("current_company", ""),
        " ".join(e.get("title", "") for e in candidate.get("career_history", [])),
        " ".join(e.get("company", "") for e in candidate.get("career_history", [])),
    ]).lower()

    for d in JD_DISQUALIFIERS:
        if d.lower() in all_text:
            return 0.0

    # Score experience range fit
    if TARGET_EXPERIENCE_MIN <= years <= TARGET_EXPERIENCE_MAX:
        exp_score = 1.0
    elif years < TARGET_EXPERIENCE_MIN:
        exp_score = years / TARGET_EXPERIENCE_MIN
    else:
        exp_score = max(0.6, 1.0 - (years - TARGET_EXPERIENCE_MAX) * 0.05)

    # Product company bonus
    product_signals = ["swiggy", "zomato", "flipkart", "amazon", "google",
                       "microsoft", "meta", "uber", "ola", "meesho", "razorpay",
                       "cred", "zepto", "phonepe", "paytm", "freshworks", "zoho",
                       "salesforce", "adobe", "atlassian", "stripe", "airbnb"]
    companies = [e.get("company", "").lower()
                 for e in candidate.get("career_history", [])]
    industries = [e.get("industry", "").lower()
                  for e in candidate.get("career_history", [])]

    product_bonus = 0.0
    if any(pc in c for pc in product_signals for c in companies):
        product_bonus = 0.10
    elif any("product" in ind or "saas" in ind or "fintech" in ind
             for ind in industries):
        product_bonus = 0.05

    # Penalize if entire career is IT services
    service_firms = ["tcs", "infosys", "wipro", "accenture",
                     "cognizant", "capgemini", "mindtree", "mphasis", "hcl"]
    all_service = all(any(sf in c for sf in service_firms) for c in companies)
    service_penalty = -0.15 if all_service and len(companies) >= 2 else 0.0

    return min(max(exp_score + product_bonus + service_penalty, 0.0), 1.0)


# ── 3. CAREER TRAJECTORY ─────────────────────────────────────────────────────

def score_trajectory(candidate):
    career = candidate.get("career_history", [])
    profile = candidate.get("profile", {})

    if not career:
        return 0.3

    senior_titles = ["senior", "lead", "principal", "staff",
                     "architect", "head", "director", "vp", "manager"]
    ai_titles = ["ml", "ai", "machine learning", "data scientist",
                 "nlp", "research engineer", "applied scientist"]

    current_title = profile.get("current_title", "").lower()

    seniority_score = 0.4
    if any(t in current_title for t in senior_titles):
        seniority_score = 1.0
    elif any(t in current_title for t in ai_titles):
        seniority_score = 0.8
    elif "engineer" in current_title or "developer" in current_title:
        seniority_score = 0.6

    # Tenure quality using duration_months field
    tenures = [e.get("duration_months", 0) / 12.0
               for e in career if e.get("duration_months")]

    tenure_score = 1.0
    if tenures:
        avg_tenure = sum(tenures) / len(tenures)
        if avg_tenure < 1.0:
            tenure_score = 0.4   # job hopper
        elif avg_tenure < 1.5:
            tenure_score = 0.7
        elif avg_tenure >= 2.0:
            tenure_score = 1.0

    # Career growth: check if roles show progression
    titles = [e.get("title", "").lower() for e in career]
    has_progression = any(t in " ".join(titles) for t in senior_titles)
    progression_bonus = 0.05 if has_progression else 0.0

    return min((seniority_score * 0.55) + (tenure_score * 0.40) +
               progression_bonus, 1.0)


# ── 4. BEHAVIORAL SIGNALS ─────────────────────────────────────────────────────

def score_behavioral(candidate):
    signals = candidate.get("redrob_signals", {})
    if not signals:
        return 0.3

    scores = {}

    rr = signals.get("recruiter_response_rate", 0) or 0
    scores["recruiter_response_rate"] = rr

    ic = signals.get("interview_completion_rate", 0) or 0
    scores["interview_completion_rate"] = ic

    otw = 1.0 if signals.get("open_to_work_flag", False) else 0.2
    scores["open_to_work_flag"] = otw

    last_active = signals.get("last_active_date", "")
    recency_score = 0.5
    if last_active:
        try:
            la = datetime.strptime(str(last_active)[:10], "%Y-%m-%d")
            days_ago = (TODAY - la).days
            if days_ago <= 7:
                recency_score = 1.0
            elif days_ago <= 30:
                recency_score = 0.85
            elif days_ago <= 90:
                recency_score = 0.65
            elif days_ago <= 180:
                recency_score = 0.35
            else:
                recency_score = 0.1
        except:
            pass
    scores["last_active_recency"] = recency_score

    pc = (signals.get("profile_completeness_score", 0) or 0) / 100
    scores["profile_completeness"] = pc

    gh = signals.get("github_activity_score", -1)
    gh_score = (gh / 100) if (gh is not None and gh >= 0) else 0.3
    scores["github_activity_score"] = gh_score

    total = sum(BEHAVIORAL_WEIGHTS[k] * scores[k] for k in BEHAVIORAL_WEIGHTS)
    return min(total, 1.0)


# ── 5. AVAILABILITY ───────────────────────────────────────────────────────────

def score_availability(candidate):
    signals = candidate.get("redrob_signals", {})

    score = 0.5

    notice = signals.get("notice_period_days", 90) or 90
    if notice <= 15:
        score += 0.35
    elif notice <= 30:
        score += 0.25
    elif notice <= 60:
        score += 0.10
    else:
        score -= 0.10

    if signals.get("willing_to_relocate", False):
        score += 0.10

    mode = signals.get("preferred_work_mode", "")
    if mode in ["hybrid", "flexible"]:
        score += 0.05

    return min(max(score, 0.0), 1.0)


# ── 6. EDUCATION ──────────────────────────────────────────────────────────────

def score_education(candidate):
    education = candidate.get("education", [])

    if not education:
        return 0.4

    tier_scores = {
        "tier_1": 1.0,
        "tier_2": 0.80,
        "tier_3": 0.60,
        "tier_4": 0.45,
    }

    relevant_fields = ["computer science", "engineering", "mathematics",
                       "statistics", "data science", "ai", "machine learning",
                       "information technology"]

    best_score = 0.4
    for edu in education:
        tier = edu.get("tier", "tier_3").lower()
        field = edu.get("field_of_study", "").lower()
        degree = edu.get("degree", "").lower()

        tier_score = tier_scores.get(tier, 0.5)
        field_bonus = 0.1 if any(f in field for f in relevant_fields) else 0.0
        postgrad_bonus = 0.05 if any(
            p in degree for p in ["m.tech", "m.e.", "mtech", "phd", "m.s."]) else 0.0

        candidate_edu_score = min(tier_score + field_bonus + postgrad_bonus, 1.0)
        best_score = max(best_score, candidate_edu_score)

    return best_score


# ── FINAL COMPOSITE SCORE ────────────────────────────────────────────────────

def score_candidate(candidate):
    components = {
        "skills_match":            score_skills(candidate),
        "experience_fit":          score_experience(candidate),
        "career_trajectory":       score_trajectory(candidate),
        "career_arc":              score_career_arc(candidate),
        "recency_weighted_skills": score_recency_weighted_skills(candidate),
        "behavioral_signals":      score_behavioral(candidate),
        "availability":            score_availability(candidate),
        "education":               score_education(candidate),
    }

    if components["experience_fit"] == 0.0:
        return 0.0, components

    # Anti keyword-stuffing multiplier
    stuffing_multiplier = detect_keyword_stuffing(candidate)
    components["stuffing_multiplier"] = stuffing_multiplier

    # Blend trajectory signals together into one score
    components["career_trajectory"] = (
        components["career_trajectory"] * 0.3 +
        components["career_arc"] * 0.4 +
        components["recency_weighted_skills"] * 0.3
    )

    # Final weighted score
    final = sum(WEIGHTS[k] * components[k] for k in WEIGHTS
                if k != "semantic_similarity"
                and k != "career_arc"
                and k != "recency_weighted_skills")

    # Apply stuffing penalty as multiplier
    final = final * stuffing_multiplier

    return round(final, 4), components