"""
Script pour récupérer le résultat du job BullMQ
"""
import requests
import json

job_id = "16"
response = requests.get(f"http://localhost:8000/agents/universal/pipeline/status/{job_id}")

print(f"Status Code: {response.status_code}\n")

if response.status_code == 200:
    data = response.json()
    
    print(f"Job ID: {data.get('job_id')}")
    print(f"Status: {data.get('status')}")
    
    if data.get('status') == 'completed':
        print("\n✅ JOB COMPLÉTÉ AVEC SUCCÈS!\n")
        
        result = data.get('result', {})
        
        # Afficher les informations clés
        print(f"Document ID: {result.get('document_id')}")
        print(f"Category: {result.get('category')}")
        print(f"Steps: {', '.join(result.get('steps', []))}")
        
        # Hot Insights
        if 'insights' in result:
            hot_insights = result['insights'].get('hot_insights', [])
            print(f"\n🔥 Hot Insights: {len(hot_insights)} trouvés")
            for idx, insight in enumerate(hot_insights[:3], 1):
                print(f"  {idx}. Chunk {insight.get('chunk_id')} (Page {insight.get('page')})")
        
        # Performance
        if 'pro_metrics' in result and 'performance' in result['pro_metrics']:
            perf = result['pro_metrics']['performance']
            print(f"\n⏱️  Performance:")
            print(f"  Total Duration: {perf.get('total_duration_sec')}s")
            if 'stages_breakdown' in perf:
                for stage, duration in perf['stages_breakdown'].items():
                    print(f"  - {stage}: {duration}s")
        
        # Graph
        if 'data' in result and 'graph' in result['data']:
            graph = result['data']['graph']
            print(f"\n🕸️  Document Graph:")
            print(f"  Nodes: {len(graph.get('nodes', []))}")
            print(f"  Edges: {len(graph.get('edges', []))}")
        
        # Chunks
        if 'data' in result:
            total_chunks = result['data'].get('total_chunks', 0)
            print(f"\n📄 Total Chunks: {total_chunks}")
        
        # Sauvegarder le résultat complet
        with open(f"job_{job_id}_result.json", "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
        print(f"\n💾 Résultat complet sauvegardé dans: job_{job_id}_result.json")
        
    elif data.get('status') == 'failed':
        print("\n❌ JOB A ÉCHOUÉ")
        print(f"Erreur: {data.get('error')}")
    else:
        print(f"\nStatut: {data.get('status')}")
else:
    print(f"Erreur: {response.text}")
