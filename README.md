# Spotify CSV -> YouTube Music

Script simples para importar playlists exportadas pelo Exportify (`.csv`) para o YouTube Music usando `ytmusicapi` com headers do navegador.

## 1. Instalar dependência

```bash
pip install ytmusicapi
```

## 2. Gerar `headers_auth.json`

1. Abra [music.youtube.com](https://music.youtube.com) logado na sua conta.
2. Abra o **DevTools** (`F12`) > aba **Network** (Rede).
3. No filtro, digite `browse`.
4. Clique em algum item da página (ex.: *Biblioteca*) para gerar uma requisição POST `/youtubei/v1/browse`.
5. Clique com o botão direito nessa requisição:
   - **Firefox**: **Copy** > **Copy Request Headers**.
   - **Chrome**: **Copy** > **Copy as cURL** (ou copie os *Request Headers* manualmente).
6. No terminal, dentro desta pasta, rode:

```bash
ytmusicapi browser
```

7. Cole os headers copiados, pressione `Enter` e depois `Ctrl+Z` + `Enter` (Windows) ou `Ctrl+D` (Linux/macOS).
   Isso criará o arquivo `headers_auth.json`.

## 3. Executar

Coloque os arquivos `.csv` na pasta `./csvs/` (ou passe outra pasta como argumento) e rode:

```bash
python import_playlists.py
```

Para ler de outra pasta (ex.: `spotify_playlists`):

```bash
python import_playlists.py spotify_playlists
```

- O nome de cada `.csv` (sem extensão, trocando `_` por espaço) vira o nome da playlist no YouTube Music.
- As faixas não encontradas são salvas em `nao_encontradas.txt`.
