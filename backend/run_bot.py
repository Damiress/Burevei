import sys
from pathlib import Path
from telegram_bot.main import main

# Добавляем backend в путь
backend_path = Path(__file__).parent
sys.path.insert(0, str(backend_path))

# Импортируем и запускаем

if __name__ == "__main__":
    main()