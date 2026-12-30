"""
Testes da API do Onça Printada.

Cada teste de segurança aqui corresponde a uma falha real encontrada em
auditoria — não são hipóteses. Se um deles ficar vermelho, a falha voltou.
"""
import hashlib
import io
import os
import sys
import time
from datetime import datetime

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main  # noqa: E402


@pytest.fixture(autouse=True)
def limpa_rate_limit():
    """A suíte faz dezenas de POSTs do mesmo host; sem zerar, ela se auto-limita."""
    main._rate_hits.clear()
    yield
    main._rate_hits.clear()


@pytest.fixture
def client():
    return TestClient(main.app)


def png_bytes(w=800, h=400, color=(240, 240, 240)):
    """Screenshot sintético com uma faixa escura fazendo as vezes de texto."""
    arr = np.full((h, w, 3), color, dtype=np.uint8)
    arr[h // 3: h // 3 + 12, 20: w - 20] = (110, 110, 110)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    return buf.getvalue()


def upload(client, data, name="print.png", ctype="image/png", **params):
    return client.post(
        "/enhance",
        files={"file": (name, data, ctype)},
        params=params or None,
    )


# ---------------------------------------------------------------------------
# Saúde e caminho feliz
# ---------------------------------------------------------------------------

def test_health(client):
    corpo = client.get("/health").json()
    assert corpo["status"] == "ok"


def test_enhance_retorna_png_e_metadados(client):
    r = upload(client, png_bytes())
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert int(r.headers["X-Image-Width"]) >= 800
    assert r.headers["X-Image-Mode"] in {"color", "bw", "highcontrast", "text", "scan"}
    assert r.headers["X-File-Hash"]
    # Sem isto o navegador não enxerga nenhum X-* numa resposta cross-origin.
    expose = r.headers["Access-Control-Expose-Headers"]
    assert "X-File-Hash" in expose and "X-Image-Mode" in expose


@pytest.mark.parametrize("mode", ["auto", "color", "bw", "highcontrast", "text", "scan"])
def test_todos_os_modos_produzem_png(client, mode):
    r = upload(client, png_bytes(), mode=mode)
    assert r.status_code == 200, r.text
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_reprocessa_pelo_cache_sem_reupload(client):
    first = upload(client, png_bytes(), mode="color", strength="light")
    file_hash = first.headers["X-File-Hash"]

    again = client.post(
        "/enhance-cached",
        params={"file_hash": file_hash, "mode": "bw", "strength": "heavy"},
    )
    assert again.status_code == 200
    assert again.headers["X-Image-Mode"] == "bw"
    assert again.headers["X-Image-Strength"] == "heavy"


def test_analyze_devolve_score_e_dimensoes(client):
    r = client.post("/analyze", files={"file": ("p.png", png_bytes(), "image/png")})
    assert r.status_code == 200
    body = r.json()
    assert 0.0 <= body["score"] <= 1.0
    assert body["width"] == 800 and body["height"] == 400
    assert body["suggested_strength"] in {"light", "medium", "heavy"}


# ---------------------------------------------------------------------------
# Segurança — cada teste abaixo cobre uma falha confirmada
# ---------------------------------------------------------------------------

def test_file_hash_com_path_traversal_nao_apaga_arquivo(client, tmp_path):
    """
    A falha: `os.path.join(CACHE_DIR, file_hash)` aceitava "../..", e cache_load
    remove o caminho quando o mtime está expirado. Ou seja: qualquer requisição
    anônima apagava um arquivo arbitrário do disco do servidor.
    """
    vitima = tmp_path / "arquivo_importante.txt"
    vitima.write_text("conteudo que nao pode sumir")
    antigo = time.time() - 99999
    os.utime(vitima, (antigo, antigo))

    relativo = os.path.relpath(vitima, main.CACHE_DIR).replace("\\", "/")
    r = client.post("/enhance-cached", params={"file_hash": relativo})

    assert r.status_code == 422
    assert vitima.exists(), "path traversal apagou o arquivo da vítima"


@pytest.mark.parametrize("mau_hash", [
    "../../etc/passwd",
    "..%2f..%2fetc%2fpasswd",
    "ABCDEF0123456789",   # maiúsculas não são geradas por hexdigest()
    "0123456789abcde",    # 15 dígitos
    "0123456789abcdef0",  # 17 dígitos
    "",
    "nao-e-um-hash",
])
def test_hash_fora_do_formato_e_recusado(client, mau_hash):
    r = client.post("/enhance-cached", params={"file_hash": mau_hash})
    assert r.status_code == 422


def test_hash_bem_formado_mas_inexistente_da_404(client):
    r = client.post("/enhance-cached", params={"file_hash": "0" * 16})
    assert r.status_code == 404


def test_imagem_com_dimensoes_absurdas_e_recusada_antes_do_decode(client):
    """Bomba de descompressão: PNG minúsculo que declara dezenas de megapixels."""
    grande = png_bytes(w=9000, h=9000, color=(255, 255, 255))
    assert len(grande) < 1_000_000, "o payload precisa ser pequeno para valer o teste"
    r = upload(client, grande)
    assert r.status_code == 413
    assert r.json()["detail"]["codigo"] == "imagem_grande_demais"
    assert "MP" in r.json()["detail"]["mensagem"]


def test_upload_acima_do_limite_e_recusado(client):
    grande = b"\x89PNG\r\n\x1a\n" + os.urandom(main.MAX_FILE_SIZE + 1024)
    r = upload(client, grande)
    assert r.status_code == 413


def test_arquivo_vazio(client):
    r = upload(client, b"")
    assert r.status_code == 422


def test_content_type_nao_suportado(client):
    r = upload(client, b"%PDF-1.4", name="doc.pdf", ctype="application/pdf")
    assert r.status_code == 422


def test_bytes_que_nao_sao_imagem(client):
    r = upload(client, b"isto nao e uma imagem, apenas texto solto")
    assert r.status_code == 422


def test_cache_cleanup_ignora_arquivos_de_terceiros(tmp_path, monkeypatch):
    """O TMPDIR é compartilhado; a limpeza só pode tocar no que este app criou."""
    monkeypatch.setattr(main, "CACHE_DIR", str(tmp_path))
    alheio = tmp_path / "arquivo_de_outro_processo.log"
    alheio.write_text("x")
    nosso = tmp_path / ("a" * 16)
    nosso.write_bytes(b"x")
    antigo = time.time() - 99999
    for f in (alheio, nosso):
        os.utime(f, (antigo, antigo))

    main.cache_cleanup()

    assert alheio.exists()
    assert not nosso.exists()


# ---------------------------------------------------------------------------
# Cabeçalhos com acento
# ---------------------------------------------------------------------------

def test_aviso_de_qualidade_sai_como_codigo(client):
    """
    R17c. Era frase em português no cabeçalho: com a interface em inglês, o
    aviso aparecia no idioma errado -- o mesmo defeito já corrigido nos erros e
    no motivo do modo, que tinha escapado aqui.
    """
    r = upload(client, png_bytes(w=120, h=90))
    assert r.headers["X-Quality-Warning"] == "imagem_minuscula"


def test_todo_cabecalho_sai_em_ascii(client):
    """R8: HTTP só carrega latin-1; um travessão derrubaria a resposta."""
    r = upload(client, png_bytes(w=120, h=90))
    assert all(v.isascii() for v in r.headers.values())


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

def test_analise_de_qualidade_penaliza_imagem_minuscula():
    minuscula = np.full((60, 60, 3), 200, dtype=np.uint8)
    grande = np.full((1400, 2000, 3), 200, dtype=np.uint8)
    grande[::7] = 30  # textura para não zerar contraste/nitidez
    assert main.analyze_input_quality(minuscula)["score"] < \
           main.analyze_input_quality(grande)["score"]
    assert main.analyze_input_quality(minuscula)["warnings"]


# ---------------------------------------------------------------------------
# Detecção automática de modo (P1)
# ---------------------------------------------------------------------------

def tela_renderizada(w=900, h=400):
    """Screenshot: grandes áreas de cor exata, texto cinza, destaque verde."""
    arr = np.full((h, w, 3), 246, dtype=np.uint8)
    for i in range(0, h, 40):
        arr[i:i + 20] = 240              # zebra de tabela
    arr[100:112, 20:w - 20] = (150, 150, 150)
    arr[200:220, w - 160:w - 40] = (60, 160, 60)
    return arr


def papel_fotografado(w=900, h=400):
    """Foto de papel: ruído de sensor em todo pixel e gradiente de iluminação."""
    rng = np.random.default_rng(7)
    base = np.linspace(190, 240, w, dtype=np.float32)
    arr = np.tile(base, (h, 1))
    arr += rng.normal(0, 9, size=(h, w))
    arr[150:170, 40:w - 40] -= 90        # uma linha de texto impresso
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    return cv2.cvtColor(arr, cv2.COLOR_GRAY2BGR)


def editor_escuro(w=900, h=400):
    """Editor de código: fundo escuro dominante com syntax highlighting."""
    arr = np.full((h, w, 3), 30, dtype=np.uint8)
    for i, cor in enumerate([(200, 120, 90), (120, 200, 140), (200, 200, 200)] * 4):
        arr[30 + i * 30: 42 + i * 30, 20: w // 2] = cor
    return arr


def test_detecta_screenshot_como_colorido():
    modo, codigo, sinal = main.detect_mode(tela_renderizada())
    assert (modo, codigo, sinal) == ("color", "tela", None)


def test_detecta_papel_como_scan():
    modo, codigo, sinal = main.detect_mode(papel_fotografado())
    assert (modo, codigo) == ("scan", "papel")
    assert 0 <= sinal < 12, "o sinal é a % de área lisa que motivou a escolha"


def test_detecta_editor_escuro_como_texto():
    modo, codigo, sinal = main.detect_mode(editor_escuro())
    assert (modo, codigo) == ("text", "editor")
    assert sinal > 50


def test_motivo_e_codigo_nao_frase():
    """
    A interface tem três idiomas. Frase em português no cabeçalho fazia o
    usuário em inglês ler metade da tela no idioma errado.
    """
    for amostra in (tela_renderizada(), papel_fotografado(), editor_escuro()):
        codigo = main.detect_mode(amostra)[1]
        assert codigo in {"tela", "editor", "papel"}
        assert " " not in codigo


def test_auto_expoe_o_sinal_que_motivou_a_escolha(client):
    r = upload(client, png_bytes(), mode="auto")
    assert r.headers["X-Mode-Reason"] in {"tela", "editor", "papel"}
    expostos = r.headers["Access-Control-Expose-Headers"]
    assert "X-Mode-Reason" in expostos


def test_auto_nunca_descarta_informacao():
    """
    R1: bw e highcontrast removem cor e tons intermediários. Descartar
    informação de uma prova é decisão do humano, nunca da heurística.
    """
    for amostra in (tela_renderizada(), papel_fotografado(), editor_escuro()):
        assert main.detect_mode(amostra)[0] not in {"bw", "highcontrast"}


def test_auto_expoe_o_motivo_da_escolha(client):
    r = upload(client, png_bytes(), mode="auto")
    assert r.status_code == 200
    assert r.headers.get("X-Mode-Reason") in {"tela", "editor", "papel"}


def test_modo_scan_declara_intensidade_nao_aplicavel(client):
    r = upload(client, png_bytes(), mode="scan", strength="heavy")
    assert r.status_code == 200
    # O pipeline de scan é fixo; ecoar "heavy" seria mentira.
    assert r.headers["X-Image-Strength"] == "n/a"


# ---------------------------------------------------------------------------
# Proveniência (P2) — o que sustenta o resultado como prova
# ---------------------------------------------------------------------------

def metadados_png(data: bytes) -> dict:
    with Image.open(io.BytesIO(data)) as im:
        return dict(im.text)


def test_resultado_carrega_proveniencia_completa(client):
    entrada = png_bytes()
    r = upload(client, entrada, mode="color", strength="light")
    meta = metadados_png(r.content)

    assert meta["OncaOriginalSHA256"] == hashlib.sha256(entrada).hexdigest()
    assert meta["Software"].startswith("Onca Printada")
    assert meta["OncaModo"] == "color"
    assert meta["OncaIntensidade"] == "light"
    assert meta["OncaDimensaoOriginal"] == "800x400"
    datetime.fromisoformat(meta["OncaProcessadoEm"])  # levanta se malformado


def test_proveniencia_declara_ausencia_de_sintese(client):
    """R1 escrito dentro do arquivo: é o que o destinatário do documento lê."""
    meta = metadados_png(upload(client, png_bytes()).content)
    declaracao = meta["OncaDeclaracao"].lower()
    assert "deterministica" in declaracao
    assert "nenhum conteudo foi sintetizado" in declaracao


def test_proveniencia_nao_vaza_nome_de_arquivo(client):
    """R16: o nome do arquivo pode conter matrícula, CPF ou nome de pessoa."""
    meta = metadados_png(
        upload(client, png_bytes(), name="balancete_servidor_12345678900.png").content
    )
    assert not any("12345678900" in v for v in meta.values())
    assert not any("balancete" in v.lower() for v in meta.values())


def test_versao_do_pipeline_vai_no_cabecalho_e_no_arquivo(client):
    r = upload(client, png_bytes())
    assert r.headers["X-Pipeline-Version"] == main.PIPELINE_VERSION
    assert main.PIPELINE_VERSION in metadados_png(r.content)["Software"]


# ---------------------------------------------------------------------------
# Limite de taxa e concorrência (P8, P15)
# ---------------------------------------------------------------------------

def test_limite_de_taxa_responde_429_com_retry_after(client, monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 3)
    main._rate_hits.clear()

    for _ in range(3):
        assert upload(client, png_bytes(w=100, h=60)).status_code in (200, 413, 422)

    r = upload(client, png_bytes(w=100, h=60))
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0
    assert r.json()["detail"]["codigo"] == "limite_de_taxa"
    assert "Tente de novo" in r.json()["detail"]["mensagem"]
    assert r.json()["detail"]["dados"]["segundos"] > 0


def test_get_nao_conta_no_limite_de_taxa(client, monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 1)
    main._rate_hits.clear()
    for _ in range(5):
        assert client.get("/health").status_code == 200


def test_ha_teto_de_pipelines_simultaneos():
    assert main.MAX_CONCURRENT >= 1
    assert main._pipeline_slots._initial_value == main.MAX_CONCURRENT


# ---------------------------------------------------------------------------
# Cota do cache (R16)
# ---------------------------------------------------------------------------

def test_cache_respeita_a_cota_apagando_o_mais_antigo(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(main, "CACHE_MAX_BYTES", 3000)

    agora = time.time()
    for i, nome in enumerate(["a" * 16, "b" * 16, "c" * 16]):
        f = tmp_path / nome
        f.write_bytes(b"x" * 2000)
        os.utime(f, (agora - (10 - i), agora - (10 - i)))  # 'a' é o mais antigo

    main.cache_cleanup()

    restantes = sorted(p.name for p in tmp_path.iterdir())
    assert "a" * 16 not in restantes, "o mais antigo devia sair primeiro"
    assert sum(p.stat().st_size for p in tmp_path.iterdir()) <= 3000


# ---------------------------------------------------------------------------
# Deskew do modo scan
# ---------------------------------------------------------------------------

def documento_com_linhas(angulo_graus=0.0, w=800, h=600):
    """Papel com linhas de texto; opcionalmente inclinado."""
    arr = np.full((h, w), 255, dtype=np.uint8)
    for y in range(60, h - 60, 40):
        arr[y:y + 6, 60:w - 60] = 0
    if angulo_graus:
        M = cv2.getRotationMatrix2D((w // 2, h // 2), angulo_graus, 1.0)
        arr = cv2.warpAffine(arr, M, (w, h), borderValue=255)
    return arr


def test_deskew_nao_gira_documento_ja_reto():
    """
    O `minAreaRect` sobre todos os pixels devolvia ângulo aleatório em tabela e
    torcia um documento que estava reto. Sem consenso, não gira.
    """
    assert main.estimar_inclinacao(documento_com_linhas(0.0)) is None


@pytest.mark.parametrize("inclinacao", [-8.0, -4.0, -1.5, 2.0, 5.0])
def test_deskew_endireita_o_documento(inclinacao):
    """
    Ida e volta: inclina, estima, aplica a correção e confere que sobrou reto.
    Testar o número devolvido esconderia um erro de sinal — que existiu.
    """
    torto = documento_com_linhas(inclinacao)
    correcao = main.estimar_inclinacao(torto)
    assert correcao is not None, "não detectou uma inclinação evidente"

    h, w = torto.shape
    M = cv2.getRotationMatrix2D((w // 2, h // 2), correcao, 1.0)
    endireitado = cv2.warpAffine(torto, M, (w, h), borderValue=255)

    residual = main.estimar_inclinacao(endireitado)
    assert residual is None or abs(residual) < 0.6,         f"sobrou {residual}° depois de corrigir {inclinacao}°"


def test_deskew_recusa_imagem_sem_linhas():
    ruido = (np.random.default_rng(3).random((400, 400)) * 255).astype(np.uint8)
    assert main.estimar_inclinacao(ruido) is None


# ---------------------------------------------------------------------------
# Códigos de erro — a interface tem três idiomas e traduz pelo código
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("codigo,fazer", [
    ("formato_nao_reconhecido", lambda c: upload(c, b"isto nao e imagem")),
    ("arquivo_vazio", lambda c: upload(c, b"")),
    ("tipo_nao_suportado", lambda c: upload(c, b"%PDF", name="d.pdf", ctype="application/pdf")),
    ("imagem_grande_demais", lambda c: upload(c, png_bytes(w=9000, h=9000))),
    ("cache_identificador_invalido",
     lambda c: c.post("/enhance-cached", params={"file_hash": "../etc/passwd"})),
    ("cache_expirado",
     lambda c: c.post("/enhance-cached", params={"file_hash": "0" * 16})),
])
def test_todo_erro_tem_codigo_estavel(client, codigo, fazer):
    """
    Sem código, o frontend só pode repassar a mensagem em português — e um
    usuário em espanhol receberia o erro no idioma errado.
    """
    corpo = fazer(client).json()["detail"]
    assert corpo["codigo"] == codigo
    assert corpo["mensagem"], "a mensagem em pt-BR serve para quem chama a API direto"


def test_erro_carrega_dados_para_interpolacao(client):
    corpo = upload(client, png_bytes(w=9000, h=9000)).json()["detail"]
    assert corpo["dados"]["limite_mp"] == main.MAX_INPUT_PIXELS // 1_000_000


def test_nenhum_erro_escapa_sem_codigo():
    """Guarda contra um HTTPException cru voltar ao código por descuido."""
    fonte = io.open(
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py"),
        encoding="utf-8",
    ).read()
    corpo = fonte.split("def erro(", 1)[1]
    assert "raise HTTPException(" not in corpo, \
        "use erro(status, codigo, mensagem) em vez de HTTPException direto"


# ---------------------------------------------------------------------------
# Versionamento da API
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("prefixo", ["", "/v1"])
def test_rotas_respondem_com_e_sem_prefixo(client, prefixo):
    """
    `/v1` é o caminho canônico; a raiz continua funcionando para não quebrar
    o frontend nem scripts existentes.
    """
    assert client.get(f"{prefixo}/health").json()["status"] == "ok"

    r = client.post(
        f"{prefixo}/enhance",
        files={"file": ("p.png", png_bytes(), "image/png")},
    )
    assert r.status_code == 200
    assert r.headers["X-Pipeline-Version"] == main.PIPELINE_VERSION


def test_hash_completo_vai_no_cabecalho(client):
    """
    O X-File-Hash de 16 dígitos é chave de cache. Para identificar a prova numa
    legenda impressa, o cliente precisa do SHA-256 inteiro.
    """
    entrada = png_bytes()
    r = upload(client, entrada)
    completo = r.headers["X-Original-SHA256"]
    assert completo == hashlib.sha256(entrada).hexdigest()
    assert len(completo) == 64
    assert r.headers["X-File-Hash"] == completo[:16]
    assert "X-Original-SHA256" in r.headers["Access-Control-Expose-Headers"]


# ---------------------------------------------------------------------------
# Conferência de leitura (OCR)
# ---------------------------------------------------------------------------
#
# O miolo é `analisar_dados_ocr`, função pura: dá para testar tudo que importa
# sem o binário do tesseract instalado. A integração real roda no CI, onde o
# pacote de sistema existe.

def dados_ocr(*palavras):
    """Monta a estrutura que o `image_to_data` devolve."""
    campos = {k: [] for k in ("text", "conf", "left", "top", "width", "height")}
    for texto, conf in palavras:
        campos["text"].append(texto)
        campos["conf"].append(conf)
        campos["left"].append(10)
        campos["top"].append(20)
        campos["width"].append(40)
        campos["height"].append(12)
    return campos


def test_analise_separa_o_que_esta_ilegivel():
    resumo = main.analisar_dados_ocr(
        dados_ocr(("CAIXA", 96), ("12.480,55", 41), ("FORNECEDORES", 88)),
        limite=70,
    )
    assert resumo["total_palavras"] == 3
    assert resumo["total_suspeitas"] == 1
    assert resumo["suspeitas"][0]["texto"] == "12.480,55"


def test_numeros_ilegiveis_vem_primeiro():
    """
    Num documento contábil, um valor mal lido custa mais que um cabeçalho mal
    lido. A ordem da lista é a ordem em que o usuário deve conferir.
    """
    resumo = main.analisar_dados_ocr(
        dados_ocr(("DESPESA", 30), ("905.220,17", 55), ("PESSOAL", 20)),
        limite=70,
    )
    assert [p["texto"] for p in resumo["suspeitas"]][0] == "905.220,17"
    assert resumo["suspeitas_numericas"] == 1


@pytest.mark.parametrize("texto,numerico", [
    ("12.480,55", True), ("R$ 1.200,00", True), ("(4.900,00)", True),
    ("-15,3%", True), ("3.3.9.03", True),
    ("FORNECEDORES", False), ("Caixa", False), ("2026/CN", False),
])
def test_reconhece_token_numerico(texto, numerico):
    resumo = main.analisar_dados_ocr(dados_ocr((texto, 50)), limite=100)
    assert resumo["suspeitas"][0]["numerico"] is numerico


def test_analise_ignora_linhas_em_branco_e_marcadores():
    """Confiança -1 marca bloco/linha, não palavra; vazio é ruído de layout."""
    resumo = main.analisar_dados_ocr(
        dados_ocr(("", -1), ("   ", 90), ("EMPENHO", 92), ("", -1)),
        limite=70,
    )
    assert resumo["total_palavras"] == 1
    assert resumo["confianca_media"] == 92.0


def test_analise_de_imagem_sem_texto_nao_quebra():
    resumo = main.analisar_dados_ocr(dados_ocr(), limite=70)
    assert resumo == {
        **resumo,
        "total_palavras": 0, "total_suspeitas": 0, "confianca_media": 0.0,
    }


def test_analise_devolve_caixa_para_marcar_na_imagem():
    caixa = main.analisar_dados_ocr(dados_ocr(("54.900,00", 33)))["suspeitas"][0]["caixa"]
    assert caixa == {"x": 10, "y": 20, "largura": 40, "altura": 12}


def test_lista_de_suspeitas_tem_teto():
    """Uma página ruim inteira não pode virar uma resposta de megabytes."""
    muitas = dados_ocr(*[(f"valor{i}", 10) for i in range(200)])
    resumo = main.analisar_dados_ocr(muitas, limite=70)
    assert resumo["total_suspeitas"] == 200
    assert len(resumo["suspeitas"]) == 60


def test_conferir_recusa_hash_invalido(client):
    r = client.post("/conferir", params={"file_hash": "../../etc/passwd"})
    # A validação do hash vem antes de qualquer coisa (R3), mesmo sem OCR.
    assert r.status_code in (422, 503)


def test_conferir_avisa_quando_o_servidor_nao_tem_ocr(client, monkeypatch):
    monkeypatch.setattr(main, "ocr_disponivel", lambda: False)
    r = client.post("/conferir", params={"file_hash": "0" * 16})
    assert r.status_code == 503
    assert r.json()["detail"]["codigo"] == "ocr_indisponivel"


def test_health_informa_se_a_conferencia_esta_disponivel(client):
    corpo = client.get("/health").json()
    assert corpo["status"] == "ok"
    assert isinstance(corpo["ocr"], bool)


@pytest.mark.skipif(not main.ocr_disponivel(), reason="tesseract não instalado")
def test_integracao_conferir_le_um_balancete(client):
    """Roda de verdade onde o binário existe (CI)."""
    from PIL import ImageDraw
    arr = np.full((300, 900, 3), 255, dtype=np.uint8)
    pil = Image.fromarray(arr)
    ImageDraw.Draw(pil).text((30, 120), "CAIXA E EQUIVALENTES 12.480,55", fill=(20, 20, 20))
    buf = io.BytesIO()
    pil.save(buf, format="PNG")

    envio = upload(client, buf.getvalue(), mode="bw")
    file_hash = envio.headers["X-File-Hash"]

    r = client.post("/conferir", params={"file_hash": file_hash, "mode": "bw"})
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["total_palavras"] > 0
    assert "texto" not in corpo, "o balancete inteiro em texto não sai do servidor"
    assert "CAIXA" in main.pytesseract.image_to_string(Image.open(io.BytesIO(envio.content)))
    assert corpo["largura"] > 0 and corpo["altura"] > 0


# ---------------------------------------------------------------------------
# Revisão de dezembro/2026
# ---------------------------------------------------------------------------

def test_transparencia_vira_papel_branco(client):
    """Regressão: o fundo transparente guardava preto e o texto sumia nele."""
    im = Image.new("RGBA", (400, 120), (0, 0, 0, 0))
    im.paste((40, 40, 40, 255), (20, 40, 200, 44))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    img = main.bytes_to_cv2(buf.getvalue())
    assert (img[5, 5] == 255).all() and (img[42, 100] == 40).all()


def test_formato_fora_da_lista_e_recusado():
    buf = io.BytesIO()
    Image.new("RGB", (50, 50)).save(buf, format="PPM")
    with pytest.raises(main.HTTPException):
        main.guard_input_size(buf.getvalue())


def test_limite_de_taxa_atras_do_nginx_e_por_pessoa(client, monkeypatch):
    """Regressão: atrás do proxy todos tinham o IP do nginx e dividiam o limite."""
    monkeypatch.setattr(main, "RATE_LIMIT", 1)
    monkeypatch.setattr(main, "CONFIAR_NO_PROXY", True)
    alvo = {"params": {"file_hash": "0" * 16}}
    assert client.post("/enhance-cached", headers={"X-Real-IP": "10.0.0.1"}, **alvo).status_code == 404
    assert client.post("/enhance-cached", headers={"X-Real-IP": "10.0.0.2"}, **alvo).status_code == 404
    assert client.post("/enhance-cached", headers={"X-Real-IP": "10.0.0.1"}, **alvo).status_code == 429


def test_sem_proxy_o_cabecalho_do_cliente_nao_vale(client, monkeypatch):
    """Forjar X-Real-IP não pode dar limite novo a cada requisição."""
    monkeypatch.setattr(main, "RATE_LIMIT", 1)
    alvo = {"params": {"file_hash": "0" * 16}}
    client.post("/enhance-cached", headers={"X-Real-IP": "1.1.1.1"}, **alvo)
    assert client.post("/enhance-cached", headers={"X-Real-IP": "2.2.2.2"}, **alvo).status_code == 429


def test_ip_de_uma_visita_nao_fica_para_sempre(client, monkeypatch):
    velho = time.monotonic() - main.RATE_WINDOW - 5
    for i in range(10_001):
        main._rate_hits[f"visita-{i}"].append(velho)
    client.post("/enhance-cached", params={"file_hash": "0" * 16})
    assert len(main._rate_hits) < 10


def test_o_que_nao_e_imagem_nao_ocupa_o_cache(client, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CACHE_DIR", str(tmp_path))
    upload(client, b"isto nao e imagem")
    assert list(tmp_path.iterdir()) == []
    upload(client, png_bytes())
    assert [main.HASH_RE.match(p.name) is not None for p in tmp_path.iterdir()] == [True]


def test_hash_dos_pixels_confere_com_o_arquivo_baixado(client):
    """É o que permite provar, depois, que ninguém editou o PNG."""
    for modo in ("color", "bw"):
        r = upload(client, png_bytes(), mode=modo)
        with Image.open(io.BytesIO(r.content)) as im:
            assert hashlib.sha256(im.convert("RGB").tobytes()).hexdigest() == im.text["OncaPixelsSHA256"]
            assert "opencv" in im.text["OncaBibliotecas"]


def test_ocr_que_estoura_o_tempo_vira_erro_com_codigo(client, monkeypatch):
    class Lento:
        class Output:
            DICT = "dict"

        @staticmethod
        def image_to_data(*a, **k):
            assert k["timeout"] > 0
            raise RuntimeError("Tesseract process timeout")

    monkeypatch.setattr(main, "pytesseract", Lento)
    monkeypatch.setattr(main, "ocr_disponivel", lambda: True)
    h = upload(client, png_bytes()).headers["X-File-Hash"]
    r = client.post("/conferir", params={"file_hash": h})
    assert (r.status_code, r.json()["detail"]["codigo"]) == (504, "ocr_demorou")


def test_resposta_com_documento_nao_e_guardada_por_ninguem(client):
    assert upload(client, png_bytes()).headers["Cache-Control"] == "no-store"


def test_conferencia_apaga_a_grade_antes_de_ler(client, monkeypatch):
    """
    Cicatriz: com grade escura o Tesseract tomava a tabela por figura e não lia
    NADA. A grade sai só da cópia que ele lê; o resultado baixado não muda.
    """
    from bench import laboratorio as lab

    caso = next(c for c in lab.casos() if c.nome == "erp_grade")
    entrada = caso.entrada()
    limpa = main.imagem.sem_reguas(entrada)
    sem_grade = lab.Caso("x", px=12, passo=20, folga=2, zebra=None).montar().desenhar()
    # Some a grade e só ela: sobra a mesma tela desenhada sem grade.
    diferentes = (np.abs(limpa.astype(int) - sem_grade.astype(int)).max(axis=2) > 0).mean()
    assert diferentes < 0.002

    vistos = []
    monkeypatch.setattr(main, "ocr_disponivel", lambda: True)
    monkeypatch.setattr(main, "conferir_leitura", lambda img, limite: vistos.append(img) or {
        "total_palavras": 0, "total_suspeitas": 0, "confianca_media": 0.0})
    png = cv2.imencode(".png", entrada)[1].tobytes()
    r = client.post("/enhance?mode=color&strength=medium", files={"file": ("a.png", png, "image/png")})
    client.post(f"/conferir?file_hash={r.headers['X-File-Hash']}&mode=color&strength=medium")
    baixado = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
    y = round(40 * baixado.shape[1] / caso.largura) + 1  # a primeira linha da grade
    assert baixado[y, 200].max() < 120, "a grade sumiu do resultado"
    assert vistos[0].shape == baixado.shape, "as marcas cairiam fora do lugar"
    assert vistos[0][y, 200].min() > 240, "a grade continuou na cópia do OCR"
