from pathlib import Path
import unicodedata


def normalizar_termo(termo: str) -> str:
    """Normaliza o texto de busca (sem espaços extras, sem acentos, casefold)."""
    if not termo:
        return ""
    texto = unicodedata.normalize("NFKD", termo.strip())
    texto = "".join(ch for ch in texto if not unicodedata.combining(ch))
    return texto.casefold()


def filtrar_pdfs(arquivos: list[Path], termo: str) -> list[Path]:
    """Filtra arquivos PDF em memória por correspondência literal no nome."""
    termo_norm = normalizar_termo(termo)
    if not termo_norm:
        return list(arquivos)

    return [
        arquivo
        for arquivo in arquivos
        if termo_norm in normalizar_termo(arquivo.stem)
        or termo_norm in normalizar_termo(arquivo.name)
    ]