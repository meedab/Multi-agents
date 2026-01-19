
import logging
import json
import litellm
import re
from typing import Dict, Any, List, Tuple, Optional
from core.config import settings
from langchain_text_splitters import RecursiveCharacterTextSplitter

class UniversalChunker:
    """
    Intelligent document chunking for Extractor Agent output.
    Detects document structure (CV, report, contract, etc.) and chunks semantically.
    """
    
    def __init__(self, chunk_size: int = None, chunk_overlap: int = None):
        self.name = "Universal Chunking Agent"
        self.forced_chunk_size = chunk_size
        self.forced_chunk_overlap = chunk_overlap
        self.chunk_size = chunk_size or settings.CHUNK_SIZE
        self.chunk_overlap = chunk_overlap or settings.CHUNK_OVERLAP
        
    def _detect_document_structure(self, text: str, doc_type: str) -> str:
        """
        Détecte si le document est structuré (CV, rapport, contrat) ou narratif.
        """
        structure_indicators = {
            "cv_resume": [
                r"FORMATION", r"EXPERIENCE", r"COMPETENCE", r"LANGUES",
                r"CERTIFICATION", r"CONTACT", r"EDUCATION", r"SKILLS",
                r"EMPLOYMENT", r"LANGUE"
            ],
            "report": [
                r"TABLE OF CONTENT", r"EXECUTIVE SUMMARY", r"CONCLUSION",
                r"CHAPTER", r"SECTION", r"INTRODUCTION", r"METHODOLOGY",
                r"FINDINGS", r"RECOMMENDATION"
            ],
            "contract": [
                r"CLAUSE", r"AGREEMENT", r"PARTY", r"OBLIGATION",
                r"LIABILITY", r"TERMINATION", r"ARTICLE", r"PARTIES"
            ],
            "technical": [
                r"API", r"ENDPOINT", r"PARAMETER", r"CONFIGURATION",
                r"DEPLOYMENT", r"INSTALLATION", r"ARCHITECTURE"
            ]
        }
        
        text_upper = text.upper()
        max_matches = 0
        detected_structure = "narrative"
        
        for structure_type, indicators in structure_indicators.items():
            matches = sum(1 for pattern in indicators if re.search(pattern, text_upper))
            if matches > max_matches:
                max_matches = matches
                detected_structure = structure_type
        
        logging.info(f"Detected structure: {detected_structure} (matches: {max_matches})")
        return detected_structure

    def _get_llm_optimized_params(self, document_data: Dict[str, Any], sample_text: str) -> Dict[str, Any]:
        """
        Demande à l'LLM les meilleurs paramètres de chunking basés sur le type et contenu.
        """
        global_metadata = document_data.get("global_metadata", {})
        document_info = document_data.get("document_info", {})
        
        doc_type = global_metadata.get("detected_document_type", "generic_document")
        category = document_info.get("detected_category", "unknown")
        
        prompt = f"""
Analyse ce document et suggère les meilleurs paramètres pour le chunking RAG.

TYPE DE DOCUMENT: {doc_type}
CATÉGORIE: {category}
TEXTE D'EXEMPLE (800 premiers caractères):
{sample_text[:800]}

RÈGLES:
1. Pour CV/résumé structuré: chunks petits (300-500 chars) par section
2. Pour rapports: chunks moyens (600-900 chars) par paragraph/section
3. Pour documents narratifs: chunks plus grands (1000-1200 chars)
4. Overlap: 10-20% de chunk_size
5. Priorité: Préserver la structure logique du document

Retourne UNIQUEMENT un JSON valide:
{{
  "chunk_size": <int>,
  "chunk_overlap": <int>,
  "structure_type": "cv_resume|report|contract|technical|narrative",
  "split_strategy": "section_based|paragraph_based|semantic",
  "reasoning": "<string courte>"
}}
"""
        try:
            response = litellm.completion(
                model=settings.LITELLM_MODEL,
                messages=[{"role": "user", "content": prompt}],
                api_key=settings.LITELLM_API_KEY,
                api_base=settings.LITELLM_API_BASE,
                temperature=0.0,
                response_format={"type": "json_object"}
            )
            params = json.loads(response.choices[0].message.content)
            logging.info(f"LLM Optimized Chunking: {params}")
            return {
                "chunk_size": int(params.get("chunk_size", self.chunk_size)),
                "chunk_overlap": int(params.get("chunk_overlap", self.chunk_overlap)),
                "structure_type": params.get("structure_type", "narrative"),
                "split_strategy": params.get("split_strategy", "paragraph_based")
            }
        except Exception as e:
            logging.warning(f"LLM Chunk Optimization Failed: {e}. Using defaults.")
            return {
                "chunk_size": self.chunk_size,
                "chunk_overlap": self.chunk_overlap,
                "structure_type": "narrative",
                "split_strategy": "paragraph_based"
            }

    def _split_by_sections(self, text: str, chunk_size: int) -> List[Tuple[str, str]]:
        """
        Divise le texte en chunks basés sur les sections (pour CV, rapports).
        Retourne [(chunk_text, section_name), ...]
        """
        # Patterns pour détecter les sections
        section_pattern = r'^(FORMATION|EXPERIENCES|COMPETENCES|LANGUES|CERTIFICATIONS|CONTACT|EDUCATION|SKILLS|EMPLOYMENT|CHAPITRE|SECTION|ARTICLE|API|ENDPOINT)\s*'
        
        lines = text.split('\n')
        chunks_with_sections = []
        current_chunk = ""
        current_section = "unknown"
        
        for line in lines:
            # Détecte nouvelle section
            match = re.match(section_pattern, line.upper())
            if match and len(current_chunk.strip()) > 20:
                # Sauvegarde le chunk précédent
                chunks_with_sections.append((current_chunk.strip(), current_section))
                current_chunk = line
                current_section = match.group(1)
            else:
                current_chunk += "\n" + line
                
            # Split si le chunk est trop grand
            if len(current_chunk) > chunk_size:
                chunks_with_sections.append((current_chunk.strip(), current_section))
                current_chunk = ""
        
        # Ajoute le dernier chunk
        if current_chunk.strip():
            chunks_with_sections.append((current_chunk.strip(), current_section))
        
        return chunks_with_sections

    def _split_by_paragraphs(self, text: str, chunk_size: int, overlap: int) -> List[str]:
        """
        Divise par paragraphes avec overlap sémantique.
        """
        # Double newline = paragraphe
        paragraphs = text.split('\n\n')
        chunks = []
        current_chunk = ""
        
        for para in paragraphs:
            if len(para.strip()) < 20:
                continue
                
            # Ajoute le paragraphe
            if len(current_chunk) + len(para) <= chunk_size:
                current_chunk += ("\n\n" if current_chunk else "") + para
            else:
                if current_chunk:
                    chunks.append(current_chunk)
                current_chunk = para
        
        if current_chunk:
            chunks.append(current_chunk)
        
        return chunks

    def _split_semantic(self, text: str, chunk_size: int, overlap: int) -> List[str]:
        """
        Splitter sémantique via LangChain avec séparateurs intelligents.
        """
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=overlap,
            length_function=len,
            separators=["\n\n", "\n", ". ", "! ", "? ", " ", ""]
        )
        return splitter.split_text(text)

    def run(self, document_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Chunk les pages du document via output de l'Extractor Agent.
        """
        logging.info(f"Starting {self.name}...")
        
        pages = document_data.get("pages", [])
        global_metadata = document_data.get("global_metadata", {})
        document_info = document_data.get("document_info", {})
        
        if not pages:
            logging.warning("No pages found in document data")
            return []
        
        file_name = document_info.get("file_name", "Document")
        doc_type = global_metadata.get("detected_document_type", "generic_document")
        document_id = document_info.get("document_id", "unknown")

        # Combine all text from pages to analyze structure and optimize
        all_text = ""
        page_mappings = [] # To keep track of which part of combined text belongs to which page
        
        for page in pages:
            page_dict = page if isinstance(page, dict) else (page.dict() if hasattr(page, 'dict') else page.model_dump() if hasattr(page, 'model_dump') else {})
            page_num = page_dict.get("unit_id") or page_dict.get("page", "unknown")
            
            # Extract text
            if isinstance(page_dict.get("text_blocks"), list):
                page_text = "\n".join(page_dict["text_blocks"])
            elif isinstance(page_dict.get("text"), list):
                page_text = "\n".join(page_dict["text"])
            else:
                page_text = page_dict.get("text", "") or page_dict.get("content", "")
            
            if page_text.strip():
                start_idx = len(all_text)
                all_text += page_text + "\n\n"
                end_idx = len(all_text)
                page_mappings.append({"start": start_idx, "end": end_idx, "number": page_num})
        
        if not all_text.strip():
            logging.warning("No text extracted from document")
            return []
        
        # 2. Détecte la structure
        detected_structure = self._detect_document_structure(all_text, doc_type)
        
        # 3. Optimise les paramètres
        if not self.forced_chunk_size:
            optimized = self._get_llm_optimized_params(document_data, all_text)
            self.chunk_size = optimized["chunk_size"]
            self.chunk_overlap = optimized["chunk_overlap"]
            split_strategy = optimized["split_strategy"]
        else:
            split_strategy = "semantic"
        
        logging.info(f"Chunking params - Size: {self.chunk_size}, Overlap: {self.chunk_overlap}, Strategy: {split_strategy}")
        
        # 4. Split selon la stratégie
        if split_strategy == "section_based":
            chunks_data = self._split_by_sections(all_text, self.chunk_size)
            # chunks_data is list of (text, section)
        elif split_strategy == "paragraph_based":
            para_chunks = self._split_by_paragraphs(all_text, self.chunk_size, self.chunk_overlap)
            chunks_data = [(c, "content") for c in para_chunks]
        else:  # semantic
            sem_chunks = self._split_semantic(all_text, self.chunk_size, self.chunk_overlap)
            chunks_data = [(c, "content") for c in sem_chunks]
        
        # 5. Crée les chunks finaux
        all_chunks = []
        chunk_id = 0
        
        for idx, (chunk_text, section_name) in enumerate(chunks_data):
            if len(chunk_text.strip()) < 20:
                continue
            
            # Find which page this chunk likely belongs to (heuristic based on first characters)
            chunk_start_sample = chunk_text[:50].strip()
            page_num = "unknown"
            for mapping in page_mappings:
                if chunk_start_sample in all_text[mapping["start"]:mapping["end"]]:
                    page_num = mapping["number"]
                    break

            # Breadcrumbs contextuels
            context_breadcrumb = f"[{file_name} | Type: {doc_type} | Section: {section_name} | Page: {page_num}]"
            
            chunk = {
                "chunk_id": chunk_id,
                "content": context_breadcrumb + "\n" + chunk_text.strip(),
                "original_content": chunk_text.strip(),
                "section": section_name,
                "page": page_num,
                "chunk_index": idx,
                "source": file_name,
                "document_id": document_id,
                "document_type": doc_type,
                "detected_structure": detected_structure,
                "chunking_params": {
                    "size": self.chunk_size,
                    "overlap": self.chunk_overlap,
                    "strategy": split_strategy
                },
                "content_length": len(chunk_text.strip())
            }
            
            # QUALITY IMPROVEMENT: Validate chunk coherence (+0.5s total)
            quality_check = self._validate_chunk_quality(chunk_text)
            chunk["quality_score"] = quality_check["score"]
            if quality_check["issues"]:
                chunk["quality_issues"] = quality_check["issues"]
            
            all_chunks.append(chunk)
            chunk_id += 1
        
        logging.info(
            f"{self.name} Finished. Created {len(all_chunks)} chunks "
            f"(Size: {self.chunk_size}, Strategy: {split_strategy}, "
            f"Structure: {detected_structure})"
        )
        
        return all_chunks
    
    def _validate_chunk_quality(self, chunk_text: str) -> dict:
        """
        Validate chunk coherence and completeness.
        Overhead: ~0.005s per chunk (~0.5s for 100 chunks)
        """
        issues = []
        score = 100
        
        if not chunk_text or len(chunk_text) < 50:
            return {"score": 0, "issues": ["Chunk trop court"]}
        
        text = chunk_text.strip()
        
        # Check if starts with lowercase (mid-sentence)
        if text and text[0].islower():
            issues.append("Débute au milieu d'une phrase")
            score -= 10
        
        # Check if ends mid-sentence
        if text and text[-1] not in '.!?\n"\'':
            issues.append("Se termine au milieu d'une phrase")
            score -= 10
        
        # Check lexical diversity
        words = text.split()
        if len(words) > 10:
            unique_ratio = len(set(word.lower() for word in words)) / len(words)
            if unique_ratio < 0.3:
                issues.append("Faible diversité lexicale")
                score -= 15
        
        return {"score": max(0, score), "issues": issues}
