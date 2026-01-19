FROM python:3.11-slim

WORKDIR /app

# Install system dependencies for OCR and PDF processing
RUN apt-get update && apt-get install -y \
    tesseract-ocr \
    tesseract-ocr-fra \
    tesseract-ocr-ara \
    libgl1 \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install
COPY rag_financial_system/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Additional requirements for agents platform if not in the main txt
RUN pip install python-docx python-pptx pandas openpyxl

# Copy entire project
COPY . .

# Environment variables
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

# Expose ports
EXPOSE 8000
EXPOSE 8001

# Default command (can be overridden)
CMD ["python", "agents_platform/app.py"]
