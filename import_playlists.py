import csv
import re
import sys
import time
from pathlib import Path

from ytmusicapi import YTMusic

AUTH_FILE = Path("browser.json")
DEFAULT_CSV_DIR = Path("./csvs")
NOT_FOUND_FILE = Path("nao_encontradas.txt")
BATCH_SIZE = 50
SEARCH_DELAY_SECONDS = 0.25

# Palavras que indicam versões alternativas (penalizadas se não estiverem no original)
ALT_KEYWORDS = [
    "remix", "live", "ao vivo", "cover", "karaoke", "sped up", "slowed",
    "acoustic", "acústico", "instrumental", "edit", "mashup", "tribute",
    "version", "versão", "remake", "demo", "session",
]


def normalize(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text


def parse_yt_duration_ms(duration_str: str) -> int | None:
    if not duration_str:
        return None
    parts = duration_str.split(":")
    try:
        if len(parts) == 2:
            return (int(parts[0]) * 60 + int(parts[1])) * 1000
        if len(parts) == 3:
            return (int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])) * 1000
    except ValueError:
        return None
    return None


def score_candidate(cand: dict, track_name: str, artist_name: str, album_name: str, duration_ms: int | None) -> int:
    cand_title = cand.get("title", "")
    cand_artists = " ".join(a.get("name", "") for a in cand.get("artists", []))
    cand_album = (cand.get("album") or {}).get("name", "")
    cand_dur_ms = cand.get("duration_seconds")
    if cand_dur_ms is not None:
        cand_dur_ms *= 1000
    else:
        cand_dur_ms = parse_yt_duration_ms(cand.get("duration", ""))

    t_norm = normalize(track_name)
    c_title_norm = normalize(cand_title)
    a_norm = normalize(artist_name)
    c_art_norm = normalize(cand_artists)
    alb_norm = normalize(album_name)
    c_alb_norm = normalize(cand_album)

    score = 0

    # 1. Título
    if c_title_norm == t_norm:
        score += 50
    elif t_norm in c_title_norm or c_title_norm in t_norm:
        score += 30
    else:
        return -999

    # 2. Artista
    first_artist = normalize(artist_name.split(",")[0].split(";")[0])
    if first_artist and (first_artist in c_art_norm or c_art_norm in a_norm):
        score += 40
    else:
        score -= 40

    # 3. Álbum
    if alb_norm and c_alb_norm:
        if alb_norm == c_alb_norm:
            score += 25
        elif alb_norm in c_alb_norm or c_alb_norm in alb_norm:
            score += 10

    # 4. Duração
    if duration_ms and cand_dur_ms:
        diff_sec = abs(duration_ms - cand_dur_ms) / 1000
        if diff_sec <= 3:
            score += 35
        elif diff_sec <= 6:
            score += 20
        elif diff_sec <= 15:
            score += 5
        elif diff_sec > 30:
            score -= 50

    # 5. Penalidade para versões alternativas não pedidas
    for kw in ALT_KEYWORDS:
        if kw in c_title_norm and kw not in t_norm:
            score -= 35

    return score


def load_tracks(csv_path: Path) -> list[tuple[str, str, str, int | None]]:
    """Lê (Track Name, Artist Name(s), Album Name, Duration (ms)) de um CSV do Exportify."""
    tracks: list[tuple[str, str, str, int | None]] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            track = (row.get("Track Name") or "").strip()
            artist = (row.get("Artist Name(s)") or "").strip()
            album = (row.get("Album Name") or "").strip()
            dur_raw = (row.get("Duration (ms)") or "").strip()
            duration_ms = int(dur_raw) if dur_raw.isdigit() else None
            if track:
                tracks.append((track, artist, album, duration_ms))
    return tracks


def search_video_id(
    ytmusic: YTMusic,
    track: str,
    artist: str,
    album: str,
    duration_ms: int | None,
) -> str | None:
    """Busca a faixa no YouTube Music e retorna o videoId com maior pontuação de fidelidade."""
    first_artist = artist.split(",")[0].split(";")[0].strip()
    query = f"{track} {first_artist}".strip()
    results = ytmusic.search(query, filter="songs", limit=8)
    if not results:
        return None

    best_cand = None
    best_score = -999
    for cand in results:
        s = score_candidate(cand, track, artist, album, duration_ms)
        if s > best_score:
            best_score = s
            best_cand = cand

    if best_cand and best_score >= 35:
        return best_cand.get("videoId")
    return None


def delete_existing_playlists(ytmusic: YTMusic, target_names: set[str]) -> None:
    """Exclui playlists existentes com o mesmo nome dos CSVs (exceto LM e SE)."""
    print("Verificando playlists existentes para limpeza...")
    existing = ytmusic.get_library_playlists(limit=100)
    for pl in existing:
        title = pl.get("title", "")
        pl_id = pl.get("playlistId")
        if title in target_names and pl_id not in ("LM", "SE"):
            print(f"  Excluindo playlist antiga: '{title}' ({pl_id})")
            try:
                ytmusic.delete_playlist(pl_id)
                time.sleep(0.5)
            except Exception as exc:
                print(f"  Erro ao excluir '{title}': {exc}")


def main() -> None:
    csv_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CSV_DIR

    if not AUTH_FILE.exists():
        print(
            f"Erro: arquivo '{AUTH_FILE}' não encontrado.\n"
            "Veja como gerar o browser.json no README.md."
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
    playlist_names = {f.stem.replace("_", " ").strip() for f in csv_files}
    delete_existing_playlists(ytmusic, playlist_names)

    not_found: list[str] = []

    for csv_path in csv_files:
        playlist_name = csv_path.stem.replace("_", " ").strip()
        tracks = load_tracks(csv_path)
        print(f"\n=== Playlist: {playlist_name} ({len(tracks)} faixas) ===")

        video_ids: list[str] = []
        seen: set[str] = set()

        for i, (track, artist, album, duration_ms) in enumerate(tracks, start=1):
            label = f"{artist} - {track}" if artist else track
            try:
                video_id = search_video_id(ytmusic, track, artist, album, duration_ms)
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
                print(f"  [{i}/{len(tracks)}] NÃO ENCONTRADA (baixa confiança): {label}")
                not_found.append(f"[{playlist_name}] {label} ({album})")

            time.sleep(SEARCH_DELAY_SECONDS)

        if not video_ids:
            print(f"Nenhuma faixa encontrada para '{playlist_name}'. Playlist não criada.")
            continue

        playlist_id = ytmusic.create_playlist(
            title=playlist_name,
            description=f"Importada de {csv_path.name} (match fiel)",
        )
        print(f"Playlist criada ({playlist_id}). Adicionando {len(video_ids)} faixas únicas em lotes de {BATCH_SIZE}...")

        for start in range(0, len(video_ids), BATCH_SIZE):
            batch = video_ids[start : start + BATCH_SIZE]
            ytmusic.add_playlist_items(playlist_id, batch, duplicates=False)
            print(f"  Lote adicionado: {start + 1}–{start + len(batch)}")
            time.sleep(0.5)

    NOT_FOUND_FILE.write_text(
        "\n".join(not_found) + ("\n" if not_found else ""),
        encoding="utf-8",
    )

    print(f"\nConcluído! {len(not_found)} música(s) não encontrada(s) ou de baixa confiança.")
    print(f"Log salvo em '{NOT_FOUND_FILE}'.")


if __name__ == "__main__":
    main()