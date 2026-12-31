import csv
import os
import re
import time
from pathlib import Path
from ytmusicapi import YTMusic

AUTH_FILE = "browser.json"
CSV_DIR = Path("csvs")
NOT_FOUND_FILE = "nao_encontradas_fiel.txt"

# Palavras que indicam versões alternativas (penalizadas se não estiverem no original)
ALT_KEYWORDS = [
    "remix", "live", "ao vivo", "cover", "karaoke", "sped up", "slowed",
    "acoustic", "acústico", "instrumental", "edit", "mashup", "tribute",
    "version", "versão", "remake", "demo", "session"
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
        elif len(parts) == 3:
            return (int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])) * 1000
    except ValueError:
        return None
    return None

def score_candidate(cand, track_name, artist_name, album_name, duration_ms):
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
        return -999  # título não tem nada a ver

    # 2. Artista (considera pelo menos o primeiro artista do Spotify)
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

    # 4. Duração (tolerância de até 6 segundos)
    if duration_ms and cand_dur_ms:
        diff_sec = abs(duration_ms - cand_dur_ms) / 1000
        if diff_sec <= 3:
            score += 35
        elif diff_sec <= 6:
            score += 20
        elif diff_sec <= 15:
            score += 5
        elif diff_sec > 30:
            score -= 50  # muito diferente, provável versão estendida/corte

    # 5. Penalidade para versões alternativas não pedidas
    for kw in ALT_KEYWORDS:
        if kw in c_title_norm and kw not in t_norm:
            score -= 35

    return score

def find_best_match(ytmusic, track_name, artist_name, album_name, duration_ms):
    query = f"{track_name} {artist_name.split(',')[0]}"
    results = ytmusic.search(query, filter="songs", limit=8)
    if not results:
        return None

    best_cand = None
    best_score = -999

    for cand in results:
        s = score_candidate(cand, track_name, artist_name, album_name, duration_ms)
        if s > best_score:
            best_score = s
            best_cand = cand

    # Só aceita se a confiança for mínima (evita jogar lixo na playlist)
    if best_cand and best_score >= 35:
        return best_cand.get("videoId")
    return None

def delete_existing_playlists(ytmusic, target_names: set[str]):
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
            except Exception as e:
                print(f"  Erro ao excluir '{title}': {e}")

def main():
    ytmusic = YTMusic(AUTH_FILE)
    csv_files = list(CSV_DIR.glob("*.csv"))
    if not csv_files:
        print(f"Nenhum arquivo .csv encontrado em {CSV_DIR.resolve()}")
        return

    playlist_names = {f.stem.replace("_", " ").strip() for f in csv_files}
    delete_existing_playlists(ytmusic, playlist_names)

    not_found = []

    for csv_file in csv_files:
        pl_name = csv_file.stem.replace("_", " ").strip()
        print(f"\nProcessando playlist: '{pl_name}'...")

        video_ids = []
        with open(csv_file, encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        for idx, row in enumerate(rows, 1):
            track = row.get("Track Name", "").strip()
            artist = row.get("Artist Name(s)", "").strip()
            album = row.get("Album Name", "").strip()
            dur_raw = row.get("Duration (ms)", "").strip()
            duration_ms = int(dur_raw) if dur_raw.isdigit() else None

            if not track:
                continue

            vid = find_best_match(ytmusic, track, artist, album, duration_ms)
            if vid:
                video_ids.append(vid)
                print(f"  [{idx}/{len(rows)}] OK: {track} - {artist}")
            else:
                not_found.append(f"[{pl_name}] {track} - {artist} ({album})")
                print(f"  [{idx}/{len(rows)}] NAO ENCONTRADA (baixa confiança): {track} - {artist}")

            time.sleep(0.25)

        if video_ids:
            # Remove videoIds duplicados mantendo a ordem original
            video_ids = list(dict.fromkeys(video_ids))
            new_pl_id = ytmusic.create_playlist(pl_name, f"Importada de {csv_file.name} (match fiel)")
            # Adiciona em lotes de 50 para evitar timeout
            for i in range(0, len(video_ids), 50):
                batch = video_ids[i:i+50]
                ytmusic.add_playlist_items(new_pl_id, batch, duplicates=False)
                time.sleep(0.5)
            print(f"Playlist '{pl_name}' recriada com {len(video_ids)} faixas únicas!")

    if not_found:
        with open(NOT_FOUND_FILE, "w", encoding="utf-8") as f:
            f.write("\n".join(not_found))
        print(f"\nConcluído! {len(not_found)} faixas de baixa confiança foram listadas em {NOT_FOUND_FILE} para você revisar.")
    else:
        print("\nConcluído! Todas as faixas bateram com alta confiança.")

if __name__ == "__main__":
    main()