import os
from dotenv import load_dotenv

load_dotenv()

JD_REQUIRED_SKILLS = [
    "embeddings", "sentence-transformers", "vector database", "faiss", "pinecone",
    "weaviate", "qdrant", "milvus", "elasticsearch", "opensearch", "hybrid search",
    "retrieval", "ranking", "reranking", "llm", "fine-tuning", "lora", "qlora",
    "ndcg", "mrr", "map", "a/b testing", "evaluation", "python", "nlp",
    "information retrieval", "semantic search", "recommendation system",
    "learning to rank", "xgboost", "neural ranking", "bge", "e5"
]

JD_NICE_TO_HAVE_SKILLS = [
    "lora", "qlora", "peft", "distributed systems", "large-scale inference",
    "open-source", "hr-tech", "recruiting", "marketplace"
]

JD_DISQUALIFIERS = [
    "marketing manager", "sales manager", "computer vision only",
    "tcs", "infosys", "wipro", "accenture", "cognizant", "capgemini"
]

TARGET_EXPERIENCE_MIN = 5
TARGET_EXPERIENCE_MAX = 9

WEIGHTS = {
    "skills_match":        0.25,
    "experience_fit":      0.18,
    "career_trajectory":   0.12,
    "behavioral_signals":  0.18,
    "availability":        0.08,
    "education":           0.04,
    "semantic_similarity": 0.15,   # NEW
}

BEHAVIORAL_WEIGHTS = {
    "recruiter_response_rate":   0.25,
    "interview_completion_rate": 0.20,
    "open_to_work_flag":         0.15,
    "last_active_recency":       0.20,
    "profile_completeness":      0.10,
    "github_activity_score":     0.10,
}

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = "llama-3.3-70b-versatile"

TOP_K_SEMANTIC = 300
FINAL_TOP_N = 100

DATA_DIR = "data"
OUTPUT_DIR = "output"
CANDIDATES_FILE = "data/candidates.jsonl"