
import hashlib
from pathlib import Path
from collections import defaultdict

import customtkinter as ctk
import pymupdf as fitz
from tkinter import messagebox


BG = "#111318"
SURFACE = "#1C2029"
BORDER = "#303541"
RED = "#E53935"
TEXT = "#F5F6FA"
MUTED = "#9BA3B4"


class DiagnosticoAcervo(ctk.CTkToplevel):

    def __init__(self, parent, pdf_dir):
        super().__init__(parent)

        self.pdf_dir = Path(pdf_dir)

        self.title("Acervo | Diagnóstico")
        self.geometry("850x620")
        self.configure(fg_color=BG)
        self.minsize(650, 450)

        self.criar_interface()
        self.transient(parent)

    def criar_interface(self):
        container = ctk.CTkFrame(
            self, fg_color="transparent"
        )
        container.pack(
            fill="both", expand=True, padx=25, pady=25
        )

        ctk.CTkLabel(
            container,
            text="Diagnóstico do acervo",
            font=("Segoe UI", 25, "bold"),
            text_color=TEXT
        ).pack(anchor="w")

        ctk.CTkLabel(
            container,
            text="Verifique a integridade e a organização dos PDFs.",
            font=("Segoe UI", 12),
            text_color=MUTED
        ).pack(anchor="w", pady=(5, 20))

        self.resumo = ctk.CTkFrame(
            container,
            fg_color=SURFACE,
            corner_radius=12,
            border_width=1,
            border_color=BORDER
        )
        self.resumo.pack(fill="x", pady=(0, 15))

        self.info = ctk.CTkLabel(
            self.resumo,
            text="Execute uma análise para ver os resultados.",
            font=("Segoe UI", 13),
            text_color=TEXT,
            justify="left"
        )
        self.info.pack(
            anchor="w", padx=18, pady=18
        )

        self.botao_analisar = ctk.CTkButton(
            container,
            text="Executar diagnóstico",
            height=40,
            fg_color=RED,
            hover_color="#C62828",
            command=self.analisar
        )
        self.botao_analisar.pack(anchor="w", pady=(0, 15))

        ctk.CTkLabel(
            container,
            text="RELATÓRIO",
            font=("Segoe UI", 10, "bold"),
            text_color=MUTED
        ).pack(anchor="w", pady=(0, 8))

        self.relatorio = ctk.CTkTextbox(
            container,
            fg_color=SURFACE,
            text_color=TEXT,
            border_width=1,
            border_color=BORDER,
            corner_radius=10,
            font=("Consolas", 12),
            wrap="word"
        )
        self.relatorio.pack(fill="both", expand=True)

    @staticmethod
    def calcular_hash(caminho):
        sha256 = hashlib.sha256()

        with open(caminho, "rb") as arquivo:
            for bloco in iter(
                lambda: arquivo.read(1024 * 1024), b""
            ):
                sha256.update(bloco)

        return sha256.hexdigest()

    def analisar(self):
        self.botao_analisar.configure(state="disabled")
        self.relatorio.delete("1.0", "end")
        self.info.configure(text="Analisando documentos...")

        try:
            arquivos = sorted(
                (
                    arquivo
                    for arquivo in self.pdf_dir.iterdir()
                    if arquivo.is_file()
                    and arquivo.suffix.lower() == ".pdf"
                ),
                key=lambda arquivo: arquivo.name.lower()
            )

            total_bytes = 0
            validos = 0
            problemas = []
            hashes = defaultdict(list)

            for arquivo in arquivos:
                try:
                    tamanho = arquivo.stat().st_size
                    total_bytes += tamanho

                    with fitz.open(arquivo) as documento:
                        if documento.page_count == 0:
                            problemas.append(
                                f"PDF SEM PÁGINAS: {arquivo.name}"
                            )
                            continue

                        # Força a leitura das páginas para
                        # detectar alguns problemas de leitura.
                        for pagina in documento:
                            pagina.get_text()

                    validos += 1

                    hashes[self.calcular_hash(arquivo)].append(
                        arquivo.name
                    )

                except Exception as erro:
                    problemas.append(
                        f"ERRO: {arquivo.name}\n"
                        f"  Detalhes: {erro}"
                    )

            duplicados = [
                nomes
                for nomes in hashes.values()
                if len(nomes) > 1
            ]

            tamanho_mb = total_bytes / (1024 * 1024)

            self.info.configure(
                text=(
                    f"PDFs encontrados: {len(arquivos)}\n"
                    f"PDFs lidos sem erro detectado: {validos}\n"
                    f"Problemas encontrados: {len(problemas)}\n"
                    f"Grupos de duplicados: {len(duplicados)}\n"
                    f"Espaço ocupado: {tamanho_mb:.2f} MB"
                )
            )

            if problemas:
                for problema in problemas:
                    self.relatorio.insert(
                        "end", f"[PROBLEMA] {problema}\n\n"
                    )

            if duplicados:
                for grupo in duplicados:
                    self.relatorio.insert(
                        "end",
                        "[POSSÍVEIS DUPLICADOS]\n"
                        + "\n".join(grupo)
                        + "\n\n"
                    )

            if not problemas and not duplicados:
                self.relatorio.insert(
                    "end",
                    "Nenhum problema detectado nesta análise.\n"
                    "Isso não garante que todos os PDFs estejam "
                    "perfeitamente íntegros."
                )

            if problemas or duplicados:
                self.relatorio.insert(
                    "end",
                    "\nAtenção: revise os resultados antes "
                    "de tomar qualquer ação."
                )

        except OSError as erro:
            messagebox.showerror(
                "Erro no diagnóstico",
                f"Não foi possível analisar a pasta:\n{erro}",
                parent=self
            )

        finally:
            self.botao_analisar.configure(state="normal")
