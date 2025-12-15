from sqlalchemy import Column, String, Integer, ForeignKey, Boolean, Text, Enum as SQLEnum
from sqlalchemy.orm import relationship
from app.shared.base_model import BaseModel
import enum


class SettingLevel(str, enum.Enum):
    """Уровень применения настроек"""
    GLOBAL = "global"           # Вся система
    ORGANIZATION = "organization"  # Организация (100 команд)
    OFFICE = "office"           # Офис
    TEAM = "team"               # Команда
    USER = "user"               # Конкретный пользователь


class NamingMode(str, enum.Enum):
    """Режимы нейминга профилей"""
    PC_HOSTNAME = "pc_hostname"     # По сетевому имени ПК (без БД)
    DB_WITH_PC = "db_with_pc"       # БД + сетевое имя
    DB_ONLY = "db_only"             # Только БД (Имя_Город_№_Пометка)


class NamingSetting(BaseModel):
    """Настройки нейминга для уровня иерархии"""
    
    __tablename__ = "naming_settings"
    
    # Уровень применения
    level = Column(SQLEnum(SettingLevel), nullable=False, index=True)
    
    # ID сущности (organization_id, office_id, team_id, user_id)
    entity_id = Column(Integer, nullable=True, index=True)
    
    # Режим нейминга
    naming_mode = Column(SQLEnum(NamingMode), nullable=False)
    
    # Принудительное применение (не давать юзеру выбирать)
    enforce = Column(Boolean, default=True, nullable=False)
    
    # Кто установил
    set_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    
    # Метаданные
    notes = Column(Text, nullable=True)
    
    # Отношения
    set_by = relationship("User", foreign_keys=[set_by_user_id])
    
    def __repr__(self):
        return f"<NamingSetting {self.level}:{self.entity_id} = {self.naming_mode}>"


# Обновляем модели организационной структуры
class Organization(BaseModel):
    """Организация (группа офисов)"""
    
    __tablename__ = "organizations"
    
    name = Column(String(100), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    
    # Отношения
    offices = relationship("Office", back_populates="organization", cascade="all, delete-orphan")
    super_admins = relationship("User", back_populates="organization")
    
    def __repr__(self):
        return f"<Organization {self.name}>"


class Office(BaseModel):
    """Офис (группа команд)"""
    
    __tablename__ = "offices"
    
    name = Column(String(100), nullable=False)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    
    # Администратор офиса
    admin_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    
    # Метаданные
    city = Column(String(50), nullable=True)
    address = Column(Text, nullable=True)
    
    # Отношения
    organization = relationship("Organization", back_populates="offices")
    admin = relationship("User", foreign_keys=[admin_user_id], back_populates="managed_office")
    teams = relationship("Team", back_populates="office", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Office {self.name}>"


class Team(BaseModel):
    """Команда"""
    
    __tablename__ = "teams"
    
    name = Column(String(100), nullable=False)
    office_id = Column(Integer, ForeignKey("offices.id", ondelete="CASCADE"), nullable=False)
    
    # Руководитель команды (Head)
    head_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    
    # Team lead
    team_lead_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    
    # Метаданные
    description = Column(Text, nullable=True)
    tags = Column(String(500), nullable=True)  # JSON
    
    # Отношения
    office = relationship("Office", back_populates="teams")
    head = relationship("User", foreign_keys=[head_user_id], back_populates="headed_teams")
    team_lead = relationship("User", foreign_keys=[team_lead_user_id])
    members = relationship("User", back_populates="team", foreign_keys="User.team_id")
    
    def __repr__(self):
        return f"<Team {self.name}>"