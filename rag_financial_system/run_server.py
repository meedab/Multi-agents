#!/usr/bin/env python3
import sys
import os

# Ajouter le répertoire courant au PYTHONPATH
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Définir la variable d'environnement pour le fichier .env
os.environ['ENV_FILE'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')

# Importer et lancer l'application
from app import app

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8002, reload=True)
