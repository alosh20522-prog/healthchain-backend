from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.modules.users import models, schemas

router = APIRouter(prefix="/users", tags=["Users"])

@router.post("/login")
def login_user(form_data: schemas.UserLogin, db: Session = Depends(get_db)):
    # البحث عن المستخدم في قاعدة البيانات عبر البريد الإلكتروني
    user = db.query(models.User).filter(models.User.email == form_data.email).first()
    
    if not user or user.password != form_data.password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="البريد الإلكتروني أو كلمة المرور غير صحيحة"
        )
    
    return {
        "status": "success",
        "message": "تم تسجيل الدخول بنجاح إلى منصة وَصَل (HealthChain)",
        "email": user.email
    }