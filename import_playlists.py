import csv
import sys
import time
from pathlib import Path

from ytmusicapi import YTMusic

AUTH_FILE = Path("browser.json")
DEFAULT_CSV_DIR = Path("./csvs")
NOT_FOUND_FILE = Path("nao_encontradas.txt")
BATCH_SIZE = 50
SEARCH_DELAY_SECONDS = 0.2


def load_tracks(csv_path: Path) -> list[tuple[str, str]]:
    """Lê (Track Name, Artist Name(s)) de um CSV exportado pelo Exportify."""
    tracks: list[tuple[str, str]] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            track = (row.get("Track Name") or "").strip()
            artist = (row.get("Artist Name(s)") or "").strip()
            if track:
                tracks.append((track, artist))
    return tracks


def search_video_id(ytmusic: YTMusic, track: str, artist: str) -> str | None:
    """Busca uma música no YouTube Music e retorna o videoId do primeiro resultado."""
    artist_query = artist.replace(";", " ")
    query = f"{track} {artist_query}".strip()
    results = ytmusic.search(query, filter="songs", limit=1)
    if results and "videoId" in results[0]:
        return results[0]["videoId"]
    return None


def main() -> None:
    csv_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CSV_DIR

    if not AUTH_FILE.exists():
        print(
            f"Erro: arquivo '{AUTH_FILE}' não encontrado.\n"
            "Execute 'ytmusicapi browser' primeiro (veja o README.md)."
        )
        sys.exit(1)

    if not csv_dir.is_dir():
        print(f"Erro: pasta '{csv_dir}' não encontrada.")
        sys.exit(1)

    csv_files = sorted(csv_dir.glob("*.csv"))
    if not csv_files:
        print(f"Nenhum arquivo .csv encontrado em '{csv_dir}'.")
        sys.exit(0)

    ytmusic = YTMusic(str(AUTH_FILE))
    not_found: list[str] = []

    for csv_path in csv_files:
        playlist_name = csv_path.stem.replace("_", " ").strip()
        tracks = load_tracks(csv_path)
        print(f"\n=== Playlist: {playlist_name} ({len(tracks)} faixas) ===")

        video_ids: list[str] = []
        seen: set[str] = set()

        for i, (track, artist) in enumerate(tracks, start=1):
            label = f"{artist} - {track}" if artist else track
            try:
                video_id = search_video_id(ytmusic, track, artist)
            except Exception as exc:
                print(f"  [{i}/{len(tracks)}] ERRO ao buscar '{label}': {exc}")
                not_found.append(f"[{playlist_name}] {label} (erro: {exc})")
                time.sleep(SEARCH_DELAY_SECONDS)
                continue

            if video_id:
                if video_id not in seen:
                    seen.add(video_id)
                    video_ids.append(video_id)
                print(f"  [{i}/{len(tracks)}] OK: {label}")
            else:
                print(f"  [{i}/{len(tracks)}] NÃO ENCONTRADA: {label}")
                not_found.append(f"[{playlist_name}] {label}")

            time.sleep(SEARCH_DELAY_SECONDS)

        if not video_ids:
            print(f"Nenhuma faixa encontrada para '{playlist_name}'. Playlist não criada.")
            continue

        playlist_id = ytmusic.create_playlist(
            title=playlist_name,
            description="Importada do Spotify via Exportify",
        )
        print(f"Playlist criada ({playlist_id}). Adicionando {len(video_ids)} faixas em lotes de {BATCH_SIZE}...")

        for start in range(0, len(video_ids), BATCH_SIZE):
            batch = video_ids[start : start + BATCH_SIZE]
            ytmusic.add_playlist_items(playlist_id, batch)
            print(f"  Lote adicionado: {start + 1}–{start + len(batch)}")

    NOT_FOUND_FILE.write_text(
        "\n".join(not_found) + ("\n" if not_found else ""),
        encoding="utf-8",
    )

    print(f"\nConcluído! {len(not_found)} música(s) não encontrada(s).")
    print(f"Log salvo em '{NOT_FOUND_FILE}'.")


if __name__ == "__main__":
    main()
