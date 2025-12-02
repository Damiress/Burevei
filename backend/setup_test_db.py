#!/usr/bin/env python
"""Setup test database"""
import asyncio
import sys
from sqlalchemy import text, create_engine
from sqlalchemy.ext.asyncio import create_async_engine
from app.core.config import settings

async def create_test_db():
    """Create test database if it doesn't exist"""
    # Connect to default postgres db
    admin_url = "postgresql+asyncpg://postgres:password@localhost:5432/postgres"
    
    engine = create_async_engine(admin_url, echo=False)
    
    async with engine.begin() as conn:
        # Check if test db exists
        result = await conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = 'multi_account_db_test'")
        )
        db_exists = result.scalar()
        
        if not db_exists:
            # Create test database
            await conn.execute(text("CREATE DATABASE multi_account_db_test"))
            print("✓ Created test database: multi_account_db_test")
        else:
            print("✓ Test database already exists: multi_account_db_test")
    
    await engine.dispose()

if __name__ == "__main__":
    asyncio.run(create_test_db())
