#!/usr/bin/env python3
"""
Serveur RAG Financial System avec patch pour pyparsing
"""
import sys
import os

# Ajouter le répertoire courant au PYTHONPATH
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Définir la variable d'environnement pour le fichier .env
os.environ['ENV_FILE'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')

# PATCH: Désactiver temporairement pyiceberg pour éviter le bug pyparsing
import warnings
warnings.filterwarnings('ignore', category=DeprecationWarning)

# Monkey-patch pour éviter le blocage de pyparsing
def patch_pyparsing():
    """Patch pyparsing pour éviter le bug de regex compilation"""
    try:
        import pyparsing
        # Désactiver le cache de regex qui cause le problème
        if hasattr(pyparsing, '_ParserElement'):
            pyparsing._ParserElement._regex_cache_size = 0
    except:
        pass

patch_pyparsing()

# Importer et lancer l'application
print("🚀 Démarrage du serveur RAG Financial System...")
print("📦 Chargement des modules...")

from app import app

if __name__ == "__main__":
    import uvicorn
    print("✅ Application chargée avec succès!")
    print("🌐 Serveur démarré sur http://0.0.0.0:8001")
    print("📚 Documentation API: http://localhost:8001/docs")
    print("\n⚠️  Appuyez sur CTRL+C pour arrêter le serveur\n")
    
    uvicorn.run(
        "app:app", 
        host="0.0.0.0", 
        port=8001, 
        reload=False,  # Désactiver le reload pour éviter les problèmes
        log_level="info"
    )
