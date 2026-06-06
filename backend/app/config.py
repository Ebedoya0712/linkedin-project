import os
from dotenv import load_dotenv

# Cargar .env de la raíz del backend
load_dotenv(dotenv_path=os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))

class Settings:
    PROJECT_NAME: str = "Job Search Optimizer"
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./jobs.db")
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    PORT: int = int(os.getenv("PORT", "8000"))

settings = Settings()
