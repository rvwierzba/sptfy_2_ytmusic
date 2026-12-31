# Spotify CSV -> YouTube Music

Scripts para importar playlists exportadas pelo Exportify (`.csv`) para o YouTube Music usando `ytmusicapi` com headers do navegador (`browser.json`).

## 1. Instalar dependência

```bash
pip install ytmusicapi
```

## 2. Gerar `browser.json`

1. Abra [music.youtube.com](https://music.youtube.com) logado na sua conta.
2. Abra o **DevTools** (`F12`) > aba **Network** (Rede).
3. No filtro, digite `browse`.
4. Clique em **Biblioteca** na página para gerar uma requisição `POST /youtubei/v1/browse`.
5. Clique na requisição `browse`, vá em **Cabeçalhos** (Headers) > seção **Cabeçalhos da requisição** (Request Headers), ative o modo **Bruto** (Raw) e copie o texto inteiro (`Cookie`, `Authorization`, `X-Goog-AuthUser`, etc.).
6. Salve esse texto no arquivo `headers.txt` dentro desta pasta (**apague a primeira linha** `POST /youtubei/v1/browse...` e garanta que `Cookie:` fique em uma única linha).
7. No terminal (PowerShell), dentro desta pasta, gere o `browser.json`:

```powershell
python -c "import ytmusicapi; raw = open('headers.txt', encoding='utf-8').read(); ytmusicapi.setup(filepath='browser.json', headers_raw=raw)"
```

*(Alternativa em Linux/macOS ou se preferir o modo interativo: `ytmusicapi browser`, cole os headers e finalize com `Enter`, `Ctrl+Z` + `Enter` no Windows ou `Ctrl+D` no Linux/macOS.)*

### Testar autenticação (opcional)

```powershell
python -c "from ytmusicapi import YTMusic; yt = YTMusic('browser.json'); print(yt.get_library_playlists(limit=5))"
```

## 3. Executar

Coloque os arquivos `.csv` na pasta `./csvs/` (ou passe outra pasta como argumento) e rode:

### Importação padrão (`import_playlists.py`)

```bash
python import_playlists.py
```

Para ler de outra pasta (ex.: `spotify_playlists`):

```bash
python import_playlists.py spotify_playlists
```

### Reimportação fiel (`reimportar_fiel.py`)

Caso já tenha rodado uma importação simples e queira refazer com limpeza automática e pontuação rigorosa (título, artista, álbum, duração e bloqueio de versões alternativas como remixes/ao vivo/covers):

```bash
python reimportar_fiel.py
```

## Observações

- O nome de cada `.csv` (sem extensão, trocando `_` por espaço) vira o nome da playlist no YouTube Music.
- Playlists antigas com o mesmo nome do `.csv` são removidas antes da recriação (as listas automáticas do sistema não são tocadas).
- As faixas duplicadas são removidas automaticamente antes do envio.
- As faixas não encontradas ou descartadas por baixa confiança são salvas em `nao_encontradas.txt` (ou `nao_encontradas_fiel.txt` no script de reimportação).