import os
import sys
import shutil
import subprocess
import threading
import hashlib
import tempfile

from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
import pymupdf as fitz

from PIL import Image, ImageDraw

from src.bemVindo import BoasVindas
from src.diagnostico import DiagnosticoAcervo
from src.busca import normalizar_termo, filtrar_pdfs


# =========================================================
# CONFIGURAÇÕES
# =========================================================

APP_NAME = "Acervo"
APP_VERSION = "1.1.0"

WINDOW_WIDTH = 1200
WINDOW_HEIGHT = 800

GRID_COLUMNS = 5
CARD_WIDTH = 190
CARD_HEIGHT = 290

THUMB_WIDTH = 145
THUMB_HEIGHT = 175
THUMBNAIL_SCALE = 1.3


# =========================================================
# PALETA DE CORES
# =========================================================

BG = "#080808"
SIDEBAR = "#0D0D0D"
SURFACE = "#151515"
SURFACE_HOVER = "#222222"
BORDER = "#303030"

ACCENT = "#E6E6E6"
ACCENT_HOVER = "#FFFFFF"
ACCENT_SOFT = "#252525"

TEXT = "#F5F5F5"
MUTED = "#A3A3A3"
WHITE = "#FFFFFF"


# =========================================================
# CAMINHOS DE RECURSOS
# =========================================================

def resource_path(relative_path):
    """
    Localiza recursos tanto no código-fonte
    quanto dentro do executável PyInstaller.
    """

    if getattr(sys, "frozen", False):
        base_path = Path(sys._MEIPASS)
    else:
        base_path = Path(__file__).resolve().parent

    return base_path / relative_path


LOGO_PNG = resource_path("assets/logo/logo.png")
ICON_ICO = resource_path("assets/logo/logo.ico")


# =========================================================
# DIRETÓRIOS DE DADOS
# =========================================================

BASE_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)

PDF_DIR = BASE_DIR / "meus_pdfs"
CACHE_DIR = BASE_DIR / ".cache" / "thumbnails"

PDF_DIR.mkdir(parents=True, exist_ok=True)
CACHE_DIR.mkdir(parents=True, exist_ok=True)


# =========================================================
# FUNÇÕES DE HASH E VALIDAÇÃO
# =========================================================

def calcular_hash(caminho):
    """
    Calcula o SHA-256 completo do conteúdo de um arquivo.

    A leitura ocorre em blocos de 65536 bytes.
    """

    sha256 = hashlib.sha256()

    with open(caminho, "rb") as arquivo:

        while True:
            bloco = arquivo.read(65536)

            if not bloco:
                break

            sha256.update(bloco)

    return sha256.hexdigest()


def validar_pdf(caminho):
    """
    Verifica se o arquivo começa com a assinatura PDF.
    """

    with open(caminho, "rb") as arquivo:
        assinatura = arquivo.read(5)

    if assinatura != b"%PDF-":
        raise ValueError(
            "O arquivo não possui uma assinatura PDF válida."
        )


# =========================================================
# FUNÇÕES DE ARQUIVO
# =========================================================

def abrir_pdf(caminho):
    """Abre o PDF no leitor padrão do sistema."""

    try:
        caminho = Path(caminho).resolve()

        if not caminho.is_file():
            raise FileNotFoundError(
                "O documento não foi encontrado."
            )

        if sys.platform.startswith("win"):
            os.startfile(str(caminho))

        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(caminho)])

        else:
            subprocess.Popen(["xdg-open", str(caminho)])

    except Exception as erro:
        messagebox.showerror(
            "Erro ao abrir PDF",
            f"Não foi possível abrir o documento.\n\n{erro}"
        )


def criar_capa_padrao():
    """Cria uma capa padrão quando não é possível gerar a miniatura."""

    imagem = Image.new(
        "RGB",
        (THUMB_WIDTH, THUMB_HEIGHT),
        SURFACE
    )

    desenho = ImageDraw.Draw(imagem)

    desenho.rounded_rectangle(
        (30, 35, 115, 140),
        radius=9,
        fill=WHITE
    )

    desenho.text(
        (47, 78),
        "PDF",
        fill="#111111"
    )

    return imagem


def obter_miniatura(caminho):
    """
    Gera ou reutiliza a miniatura da primeira página do PDF.

    O cache utiliza o SHA-256 do conteúdo.
    A gravação é feita por arquivo temporário e os.replace().
    """

    caminho = Path(caminho)
    arquivo_temporario = None

    try:
        file_hash = calcular_hash(caminho)

        cache_file = CACHE_DIR / f"{file_hash}.png"

        # Tenta reutilizar o cache existente.
        if cache_file.is_file():

            try:
                with Image.open(cache_file) as imagem:
                    return imagem.convert("RGB")

            except (OSError, ValueError):
                pass

        # Abre o documento.
        with fitz.open(caminho) as documento:

            if documento.page_count == 0:
                return criar_capa_padrao()

            pagina = documento.load_page(0)

            pix = pagina.get_pixmap(
                matrix=fitz.Matrix(
                    THUMBNAIL_SCALE,
                    THUMBNAIL_SCALE
                ),
                alpha=False
            )

            imagem = Image.frombytes(
                "RGB",
                (pix.width, pix.height),
                pix.samples
            )

        imagem.thumbnail(
            (THUMB_WIDTH, THUMB_HEIGHT)
        )

        fundo = Image.new(
            "RGB",
            (THUMB_WIDTH, THUMB_HEIGHT),
            "#FFFFFF"
        )

        x = (THUMB_WIDTH - imagem.width) // 2
        y = (THUMB_HEIGHT - imagem.height) // 2

        fundo.paste(imagem, (x, y))

        # Confirma que o arquivo continua existindo
        # e que seu conteúdo não mudou.
        if not caminho.is_file():
            return fundo

        if calcular_hash(caminho) != file_hash:
            return fundo

        # Cria arquivo temporário no diretório do cache.
        with tempfile.NamedTemporaryFile(
            suffix=".tmp",
            prefix="thumbnail_",
            dir=CACHE_DIR,
            delete=False
        ) as arquivo_temp:

            arquivo_temporario = Path(arquivo_temp.name)

        # Grava a imagem temporariamente.
        fundo.save(
            arquivo_temporario,
            format="PNG"
        )

        # Substituição atômica.
        os.replace(
            arquivo_temporario,
            cache_file
        )

        arquivo_temporario = None

        return fundo

    except Exception:
        return criar_capa_padrao()

    finally:

        if arquivo_temporario is not None:

            try:
                arquivo_temporario.unlink()

            except FileNotFoundError:
                pass

            except OSError:
                pass


def listar_pdfs():
    """Lista os PDFs da biblioteca local."""

    try:
        return sorted(
            (
                arquivo
                for arquivo in PDF_DIR.iterdir()
                if arquivo.is_file()
                and arquivo.suffix.lower() == ".pdf"
            ),
            key=lambda arquivo: arquivo.name.lower()
        )

    except OSError:
        return []


# =========================================================
# APLICAÇÃO ACERVO
# =========================================================

class Acervo(ctk.CTk):

    def __init__(self):
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")

        self.title(f"{APP_NAME} | Biblioteca de PDFs")

        self.geometry(
            f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}"
        )

        self.resizable(False, False)
        self.configure(fg_color=BG)

        # Ícone da aplicação.
        if ICON_ICO.is_file():

            try:
                self.iconbitmap(str(ICON_ICO))

            except Exception:
                pass

        self.criar_interface()

        # parte de teste de novas funcionalidades
        self.pdfs_carregados = []
        self.termo_pesquisa = ""
        self.miniaturas_por_pdf = {}
        self.capas_carregadas = False
        self.versao_carregamento = 0
        self.miniaturas = []

        self.atualizar_biblioteca()

    # =====================================================
    # INTERFACE
    # =====================================================

    def criar_interface(self):

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.criar_sidebar()
        self.criar_area_principal()

    # =====================================================
    # DIAGNÓSTICO
    # =====================================================

    def abrir_diagnostico(self):
        """Abre a janela de diagnóstico dos PDFs."""

        DiagnosticoAcervo(self, PDF_DIR)

    # =====================================================
    # BARRA LATERAL
    # =====================================================

    def criar_sidebar(self):

        self.sidebar = ctk.CTkFrame(
            self,
            width=220,
            corner_radius=0,
            fg_color=SIDEBAR
        )

        self.sidebar.grid(
            row=0,
            column=0,
            sticky="nsew"
        )

        self.sidebar.grid_propagate(False)

        # CABEÇALHO

        logo_frame = ctk.CTkFrame(
            self.sidebar,
            fg_color="transparent"
        )

        logo_frame.pack(
            fill="x",
            padx=22,
            pady=(28, 35)
        )

        ctk.CTkLabel(
            logo_frame,
            text=APP_NAME,
            font=("Segoe UI", 29, "bold"),
            text_color=TEXT,
            fg_color="transparent"
        ).pack(side="left")

        # MENU

        ctk.CTkLabel(
            self.sidebar,
            text="BIBLIOTECA",
            font=("Segoe UI", 10, "bold"),
            text_color=MUTED,
            anchor="w"
        ).pack(
            fill="x",
            padx=22,
            pady=(0, 10)
        )

        self.botao_biblioteca = ctk.CTkButton(
            self.sidebar,
            text="  Meus documentos",
            anchor="w",
            height=42,
            corner_radius=12,
            fg_color=ACCENT_SOFT,
            hover_color=SURFACE_HOVER,
            text_color=WHITE,
            font=("Segoe UI", 13),
            command=self.atualizar_biblioteca
        )

        self.botao_biblioteca.pack(
            fill="x",
            padx=12,
            pady=4
        )

        self.botao_importar = ctk.CTkButton(
            self.sidebar,
            text="  +  Importar PDFs",
            anchor="w",
            height=42,
            corner_radius=12,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            text_color="#111111",
            font=("Segoe UI", 13, "bold"),
            command=self.importar_pdfs
        )

        self.botao_importar.pack(
            fill="x",
            padx=12,
            pady=4
        )

        self.botao_diagnostico = ctk.CTkButton(
            self.sidebar,
            text="  Diagnóstico do acervo",
            anchor="w",
            height=42,
            corner_radius=12,
            fg_color=SURFACE,
            hover_color=SURFACE_HOVER,
            text_color=TEXT,
            font=("Segoe UI", 13),
            command=self.abrir_diagnostico
        )

        self.botao_diagnostico.pack(
            fill="x",
            padx=12,
            pady=4
        )

        ctk.CTkFrame(
            self.sidebar,
            height=1,
            fg_color=BORDER
        ).pack(
            fill="x",
            padx=18,
            pady=(25, 15)
        )

        # ARMAZENAMENTO

        ctk.CTkLabel(
            self.sidebar,
            text="ARMAZENAMENTO LOCAL",
            font=("Segoe UI", 9, "bold"),
            text_color=MUTED
        ).pack(
            anchor="w",
            padx=22
        )

        ctk.CTkLabel(
            self.sidebar,
            text="Seus documentos ficam armazenados no computador.",
            font=("Segoe UI", 10),
            text_color=MUTED,
            wraplength=175,
            justify="left"
        ).pack(
            anchor="w",
            padx=22,
            pady=(7, 0)
        )

        # RODAPÉ

        rodape = ctk.CTkFrame(
            self.sidebar,
            fg_color="transparent"
        )

        rodape.pack(
            side="bottom",
            fill="x",
            padx=18,
            pady=18
        )

        ctk.CTkLabel(
            rodape,
            text=f"{APP_NAME}\nv{APP_VERSION}",
            font=("Segoe UI", 10),
            text_color="#737373",
            justify="left"
        ).pack(
            side="left",
            anchor="center"
        )

    # =====================================================
    # ÁREA PRINCIPAL
    # =====================================================

    def criar_area_principal(self):

        self.main_area = ctk.CTkFrame(
            self,
            fg_color=BG,
            corner_radius=0
        )

        self.main_area.grid(
            row=0,
            column=1,
            sticky="nsew"
        )

        self.main_area.grid_columnconfigure(
            0,
            weight=1
        )

        self.main_area.grid_rowconfigure(
            3,
            weight=1
        )

        header = ctk.CTkFrame(
            self.main_area,
            fg_color="transparent"
        )

        header.grid(
            row=0,
            column=0,
            sticky="ew",
            padx=30,
            pady=(28, 12)
        )

        titulo_area = ctk.CTkFrame(
            header,
            fg_color="transparent"
        )

        titulo_area.pack(
            side="left",
            fill="x",
            expand=True
        )

        ctk.CTkLabel(
            titulo_area,
            text="Minha biblioteca",
            font=("Segoe UI", 27, "bold"),
            text_color=TEXT
        ).pack(anchor="w")

        ctk.CTkLabel(
            titulo_area,
            text="Todos os seus documentos em um só lugar.",
            font=("Segoe UI", 12),
            text_color=MUTED
        ).pack(
            anchor="w",
            pady=(4, 0)
        )

        self.botao_atualizar = ctk.CTkButton(
            header,
            text="Atualizar",
            width=100,
            height=36,
            corner_radius=12,
            fg_color=SURFACE,
            hover_color=SURFACE_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=TEXT,
            command=self.atualizar_biblioteca
        )

        self.botao_atualizar.pack(
            side="right",
            padx=(10, 0)
        )

        barra_pesquisa = ctk.CTkFrame(
            self.main_area,
            fg_color="transparent"
        )

        barra_pesquisa.grid(
            row=1,
            column=0,
            sticky="ew",
            padx=30,
            pady=(0, 12)
        )

        barra_pesquisa.grid_columnconfigure(0, weight=1)

        self.entrada_pesquisa = ctk.CTkEntry(
            barra_pesquisa,
            placeholder_text="Pesquisar PDF pelo nome...",
            height=36,
            corner_radius=10,
            fg_color=SURFACE,
            border_color=BORDER,
            text_color=TEXT,
            placeholder_text_color=MUTED
        )

        self.entrada_pesquisa.grid(row=0, column=0, sticky="ew")
        self.entrada_pesquisa.bind(
            "<KeyRelease>",
            lambda _evento: self.filtrar_biblioteca()
        )

        self.botao_limpar_pesquisa = ctk.CTkButton(
            barra_pesquisa,
            text="Limpar",
            width=80,
            height=36,
            corner_radius=10,
            fg_color=SURFACE,
            hover_color=SURFACE_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=TEXT,
            command=self.limpar_pesquisa
        )

        self.botao_limpar_pesquisa.grid(row=0, column=1, padx=(8, 0))

        self.contador = ctk.CTkLabel(
            self.main_area,
            text="0 documentos",
            font=("Segoe UI", 12, "bold"),
            text_color=MUTED
        )

        self.contador.grid(
            row=2,
            column=0,
            sticky="w",
            padx=30,
            pady=(0, 12)
        )

        self.area_pdfs = ctk.CTkScrollableFrame(
            self.main_area,
            fg_color="transparent",
            corner_radius=0,
            scrollbar_button_color="#3A3A3A",
            scrollbar_button_hover_color=ACCENT
        )

        self.area_pdfs.grid(
            row=3,
            column=0,
            sticky="nsew",
            padx=(25, 18),
            pady=(0, 15)
        )

        for coluna in range(GRID_COLUMNS):

            self.area_pdfs.grid_columnconfigure(
                coluna,
                weight=1,
                uniform="pdf_colunas"
            )

    # =====================================================
    # PESQUISA E ATUALIZAÇÃO DA BIBLIOTECA
    # =====================================================

    def limpar_pesquisa(self):
        self.entrada_pesquisa.delete(0, "end")
        self.termo_pesquisa = ""
        self.filtrar_biblioteca()

    def filtrar_biblioteca(self):
        self.termo_pesquisa = normalizar_termo(self.entrada_pesquisa.get())
        filtrados = filtrar_pdfs(self.pdfs_carregados, self.termo_pesquisa)

        self.versao_carregamento += 1
        versao_atual = self.versao_carregamento

        if not self.pdfs_carregados:
            self.contador.configure(text="0 documentos")
            self.mostrar_biblioteca_vazia()
            return

        if not filtrados:
            self.contador.configure(text="0 documentos encontrados")
            self.mostrar_sem_resultados()
            return

        if self.capas_carregadas and all(
            str(arq.resolve()) in self.miniaturas_por_pdf for arq in filtrados
        ):
            resultados = [
                (arq, self.miniaturas_por_pdf[str(arq.resolve())])
                for arq in filtrados
            ]
            self.exibir_documentos(resultados, versao_atual)
        else:
            texto = (
                f"{len(filtrados)} documento"
                if len(filtrados) == 1
                else f"{len(filtrados)} documentos"
            )
            self.contador.configure(text=f"{texto} • Carregando capas...")
            threading.Thread(
                target=self.carregar_capas,
                args=(filtrados, versao_atual),
                daemon=True
            ).start()

    def atualizar_biblioteca(self):
        self.pdfs_carregados = listar_pdfs()
        ids_atuais = {str(arq.resolve()) for arq in self.pdfs_carregados}
        self.miniaturas_por_pdf = {
            chave: img
            for chave, img in self.miniaturas_por_pdf.items()
            if chave in ids_atuais
        }
        self.capas_carregadas = False
        self.filtrar_biblioteca()

    # =====================================================
    # ESTADOS VAZIOS
    # =====================================================

    def mostrar_sem_resultados(self):
        for widget in self.area_pdfs.winfo_children():
            widget.destroy()

        self.miniaturas.clear()

        vazio = ctk.CTkFrame(
            self.area_pdfs,
            fg_color=SURFACE,
            corner_radius=16,
            border_width=1,
            border_color=BORDER
        )

        vazio.grid(
            row=0,
            column=0,
            columnspan=GRID_COLUMNS,
            sticky="ew",
            padx=8,
            pady=30
        )

        ctk.CTkLabel(
            vazio,
            text="Nenhum documento encontrado",
            font=("Segoe UI", 18, "bold"),
            text_color=TEXT
        ).pack(pady=(24, 6))

        ctk.CTkLabel(
            vazio,
            text="Tente outro termo ou limpe a pesquisa.",
            font=("Segoe UI", 12),
            text_color=MUTED
        ).pack(pady=(0, 14))

        ctk.CTkButton(
            vazio,
            text="Limpar pesquisa",
            height=38,
            corner_radius=10,
            fg_color=SURFACE_HOVER,
            hover_color=ACCENT_SOFT,
            text_color=WHITE,
            command=self.limpar_pesquisa
        ).pack(pady=(0, 24))

    def mostrar_biblioteca_vazia(self):

        for widget in self.area_pdfs.winfo_children():
            widget.destroy()

        self.miniaturas.clear()

        vazio = ctk.CTkFrame(
            self.area_pdfs,
            fg_color=SURFACE,
            corner_radius=16,
            border_width=1,
            border_color=BORDER
        )

        vazio.grid(
            row=0,
            column=0,
            columnspan=GRID_COLUMNS,
            sticky="ew",
            padx=8,
            pady=30
        )

        ctk.CTkLabel(
            vazio,
            text="▤",
            font=("Segoe UI", 48),
            text_color=ACCENT
        ).pack(pady=(28, 5))

        ctk.CTkLabel(
            vazio,
            text="Sua biblioteca está vazia",
            font=("Segoe UI", 19, "bold"),
            text_color=TEXT
        ).pack(pady=(5, 5))

        ctk.CTkLabel(
            vazio,
            text="Importe um PDF para começar sua coleção.",
            font=("Segoe UI", 12),
            text_color=MUTED
        ).pack(pady=(0, 15))

        ctk.CTkButton(
            vazio,
            text="Importar documentos",
            height=42,
            corner_radius=12,
            fg_color="transparent",
            hover_color="#222222",
            text_color="#FFFFFF",
            border_width=1,
            border_color="#E6E6E6",
            font=("Segoe UI", 13, "bold"),
            command=self.importar_pdfs
        ).pack(pady=(0, 28))

    # =====================================================
    # HOVER DOS CARTÕES
    # =====================================================

    def configurar_hover_cartao(self, cartao):
        """
        Registra os eventos de hover no cartão e em todos
        os seus descendentes.
        """

        def entrar(evento):
            try:
                if cartao.winfo_exists():
                    cartao.configure(
                        border_color=ACCENT
                    )
            except Exception:
                pass

        def sair(evento):
            try:
                if not cartao.winfo_exists():
                    return

                x = cartao.winfo_pointerx() - cartao.winfo_rootx()
                y = cartao.winfo_pointery() - cartao.winfo_rooty()

                largura = cartao.winfo_width()
                altura = cartao.winfo_height()

                if not (0 <= x < largura and 0 <= y < altura):
                    cartao.configure(
                        border_color=BORDER
                    )

            except Exception:
                pass

        def registrar_eventos(widget):
            try:
                widget.bind("<Enter>", entrar, add="+")
                widget.bind("<Leave>", sair, add="+")

                for filho in widget.winfo_children():
                    registrar_eventos(filho)

            except Exception:
                pass

        registrar_eventos(cartao)

    # =====================================================
    # MINIATURAS DOS PDFs
    # =====================================================

    def carregar_capas(self, arquivos, versao):

        resultados = []

        for arquivo in arquivos:
            chave = str(arquivo.resolve())
            imagem = self.miniaturas_por_pdf.get(chave)

            if imagem is None:
                try:
                    imagem = obter_miniatura(arquivo)
                except Exception:
                    imagem = criar_capa_padrao()
                self.miniaturas_por_pdf[chave] = imagem

            resultados.append((arquivo, imagem))

        self.capas_carregadas = True

        try:
            self.after(
                0,
                lambda: self.exibir_documentos(
                    resultados,
                    versao
                )
            )

        except Exception:
            pass

    def exibir_documentos(self, resultados, versao):

        if versao != self.versao_carregamento:
            return

        for widget in self.area_pdfs.winfo_children():
            widget.destroy()

        self.miniaturas.clear()

        for indice, (arquivo, imagem) in enumerate(resultados):

            linha = indice // GRID_COLUMNS
            coluna = indice % GRID_COLUMNS

            cartao = ctk.CTkFrame(
                self.area_pdfs,
                width=CARD_WIDTH,
                height=CARD_HEIGHT,
                fg_color=SURFACE,
                corner_radius=16,
                border_width=1,
                border_color=BORDER
            )

            cartao.grid(
                row=linha,
                column=coluna,
                padx=7,
                pady=7,
                sticky="n"
            )

            cartao.grid_propagate(False)

            capa = ctk.CTkImage(
                light_image=imagem,
                dark_image=imagem,
                size=(THUMB_WIDTH, THUMB_HEIGHT)
            )

            self.miniaturas.append(capa)

            ctk.CTkButton(
                cartao,
                text="",
                image=capa,
                width=THUMB_WIDTH,
                height=THUMB_HEIGHT,
                fg_color="#202020",
                hover_color=SURFACE_HOVER,
                corner_radius=10,
                command=lambda caminho=arquivo: abrir_pdf(caminho)
            ).pack(pady=(12, 8))

            nome = arquivo.stem

            if len(nome) > 23:
                nome = nome[:20] + "..."

            ctk.CTkLabel(
                cartao,
                text=nome,
                font=("Segoe UI", 12, "bold"),
                text_color=TEXT,
                anchor="w"
            ).pack(
                fill="x",
                padx=12
            )

            ctk.CTkLabel(
                cartao,
                text="Documento PDF",
                font=("Segoe UI", 10),
                text_color=MUTED,
                anchor="w"
            ).pack(
                fill="x",
                padx=12,
                pady=(3, 0)
            )

            ctk.CTkButton(
                cartao,
                text="Remover",
                width=100,
                height=26,
                corner_radius=8,
                fg_color="#702B2B",
                hover_color="#963838",
                text_color=WHITE,
                font=("Segoe UI", 11, "bold"),
                command=lambda caminho=arquivo: self.remover_pdf(caminho)
            ).pack(
                pady=(5, 8)
            )

            self.configurar_hover_cartao(cartao)

        quantidade = len(resultados)

        texto = (
            f"{quantidade} documento"
            if quantidade == 1
            else f"{quantidade} documentos"
        )

        self.contador.configure(text=texto)

    # =====================================================
    # REMOVER PDF E MINIATURA
    # =====================================================

    def remover_pdf(self, caminho):
        """
        Remove o PDF da biblioteca e sua miniatura correspondente.

        O cache só é apagado se não existir outro PDF
        com o mesmo conteúdo na biblioteca.
        """

        try:
            caminho = Path(caminho).resolve()
            pasta_pdf = PDF_DIR.resolve()

            if caminho.parent != pasta_pdf:
                messagebox.showerror(
                    "Operação não permitida",
                    "Este documento não pertence à pasta meus_pdfs.",
                    parent=self
                )
                return

            if caminho.suffix.lower() != ".pdf":
                messagebox.showerror(
                    "Arquivo inválido",
                    "Somente arquivos PDF podem ser removidos.",
                    parent=self
                )
                return

            if not caminho.is_file():
                messagebox.showerror(
                    "Arquivo não encontrado",
                    "O documento não foi encontrado.",
                    parent=self
                )
                self.atualizar_biblioteca()
                return

            confirmar = messagebox.askyesno(
                "Remover documento",
                f"Tem certeza de que deseja excluir este PDF?\n\n"
                f"{caminho.name}\n\n"
                "O arquivo será removido permanentemente "
                "da pasta meus_pdfs.",
                parent=self
            )

            if not confirmar:
                return

            file_hash = calcular_hash(caminho)
            cache_file = CACHE_DIR / f"{file_hash}.png"

            caminho.unlink()
            self.miniaturas_por_pdf.pop(str(caminho), None)

            outro_arquivo_igual = False

            for outro_pdf in listar_pdfs():
                try:
                    if calcular_hash(outro_pdf) == file_hash:
                        outro_arquivo_igual = True
                        break
                except OSError:
                    continue

            erro_cache = None

            if not outro_arquivo_igual:
                try:
                    cache_file.unlink()
                except FileNotFoundError:
                    pass
                except OSError as erro:
                    erro_cache = str(erro)

            self.atualizar_biblioteca()

            if erro_cache:
                messagebox.showwarning(
                    "PDF removido com aviso",
                    "O PDF foi excluído, mas sua miniatura "
                    "não pôde ser removida do cache.\n\n"
                    f"Detalhes: {erro_cache}",
                    parent=self
                )
            else:
                messagebox.showinfo(
                    "Documento removido",
                    "O PDF foi removido da biblioteca com sucesso.",
                    parent=self
                )

        except FileNotFoundError:
            messagebox.showerror(
                "Arquivo não encontrado",
                "O documento já foi removido ou não está mais disponível.",
                parent=self
            )
            self.atualizar_biblioteca()

        except OSError as erro:
            messagebox.showerror(
                "Erro ao remover",
                f"Não foi possível excluir o documento.\n\n{erro}",
                parent=self
            )

        except Exception as erro:
            messagebox.showerror(
                "Erro inesperado",
                f"Ocorreu um erro ao remover o documento.\n\n{erro}",
                parent=self
            )

    # =====================================================
    # IMPORTAR DOCUMENTOS
    # =====================================================

    def importar_pdfs(self):

        arquivos = filedialog.askopenfilenames(
            parent=self,
            title="Selecionar documentos PDF",
            filetypes=[
                ("Arquivos PDF", "*.pdf")
            ]
        )

        if not arquivos:
            return

        importados = 0
        duplicados = 0
        ignorados = 0
        erros = []

        hashes_existentes = set()

        for pdf_existente in listar_pdfs():
            try:
                hashes_existentes.add(
                    calcular_hash(pdf_existente)
                )
            except OSError as erro:
                erros.append(
                    f"{pdf_existente.name}: "
                    f"não foi possível calcular o hash ({erro})"
                )

        for origem_str in arquivos:
            origem = Path(origem_str)

            try:
                if not origem.is_file():
                    raise FileNotFoundError("Arquivo não encontrado.")

                if origem.suffix.lower() != ".pdf":
                    raise ValueError("O arquivo não possui extensão PDF.")

                validar_pdf(origem)

                with fitz.open(origem) as documento:
                    if documento.page_count == 0:
                        raise ValueError("O PDF não possui páginas.")

                hash_origem = calcular_hash(origem)

                if hash_origem in hashes_existentes:
                    duplicados += 1
                    continue

                destino = PDF_DIR / origem.name

                if destino.exists():
                    base = origem.stem
                    extensao = origem.suffix
                    numero = 1

                    while destino.exists():
                        destino = PDF_DIR / f"{base} ({numero}){extensao}"
                        numero += 1

                shutil.copy2(origem, destino)

                hash_destino = calcular_hash(destino)

                if hash_destino != hash_origem:
                    try:
                        destino.unlink()
                    except OSError:
                        pass

                    raise OSError(
                        "A verificação da cópia falhou. "
                        "O arquivo foi removido do destino."
                    )

                hashes_existentes.add(hash_origem)
                importados += 1

            except Exception as erro:
                ignorados += 1
                erros.append(f"{origem.name}: {erro}")

        self.atualizar_biblioteca()

        mensagem = (
            f"Importados: {importados}\n"
            f"Duplicados ignorados: {duplicados}\n"
            f"Com erro: {ignorados}"
        )

        if erros:
            detalhes = "\n".join(erros[:5])

            if len(erros) > 5:
                detalhes += f"\n... e mais {len(erros) - 5} erro(s)."

            messagebox.showwarning(
                "Importação concluída com avisos",
                f"{mensagem}\n\n{detalhes}",
                parent=self
            )
        else:
            messagebox.showinfo(
                "Importação concluída",
                mensagem,
                parent=self
            )


# =========================================================
# INICIALIZAÇÃO
# =========================================================

if __name__ == "__main__":

    app = Acervo()

    app.withdraw()

    tela_boas_vindas = BoasVindas(
        parent=app,
        ao_avancar=app.deiconify,
        ao_cancelar=app.destroy
    )

    app.mainloop()