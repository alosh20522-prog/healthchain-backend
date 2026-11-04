from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # إعدادات قاعدة البيانات (يمكن ربطها بملف .env لاحقاً بكل سهولة)
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/healthchain_db"
    
    # إعدادات عامة للمشروع
    PROJECT_NAME: str = "HealthChain Backend (وَصَل)"
    VERSION: str = "1.0.0"

    class Config:
        env_file = ".env"

# إنشاء نسخة عامة يتم استدعاؤها في باقي ملفات المشروع
settings = Settings()