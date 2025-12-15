from sqlalchemy import Column, String, Integer, ForeignKey, Text
from sqlalchemy.orm import relationship
from app.shared.base_model import BaseModel


class Team(BaseModel):
    """Команда/отдел"""
    
    __tablename__ = "teams"
    
    name = Column(String(100), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    
    # Руководитель команды
    head_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    
    # Метаданные
    tags = Column(String(500), nullable=True)  # JSON: ["sales", "outbound"]
    
    # Отношения
    members = relationship("User", back_populates="team", foreign_keys="User.team_id")
    head = relationship("User", foreign_keys=[head_user_id])
    
    def __repr__(self):
        return f"<Team {self.name}>"