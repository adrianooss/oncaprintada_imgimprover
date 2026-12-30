FROM python:3.13-slim

# tesseract-ocr é a conferência de leitura. Fica no servidor de propósito:
# um modelo com visão exigiria mandar balancete com CPF para fora (R15/R16).
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    tesseract-ocr \
    tesseract-ocr-por \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
# Sem bytecode em disco: o filesystem do container é read-only em produção.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# O processo que decodifica bytes não confiáveis (OpenCV/libpng/libwebp, C com
# histórico de heap overflow) não pode ser root: como root, um bug de decoder
# reescreve /app e qualquer escape de container chega ao host com privilégio.
RUN useradd --create-home --uid 10001 onca && chown -R onca:onca /app
USER onca

EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
