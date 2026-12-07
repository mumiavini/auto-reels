# auto-reels

Gera rascunhos de Reels a partir do seu banco de fotos e vídeos. A IA etiqueta o material pelo clima, escolhe e ordena os shots, e o script monta um edit vertical (1080×1920) com os cortes caindo na batida da música.

A ideia não é postar no automático. O script faz o trabalho braçal (catalogar, combinar, cortar no ritmo) e você só escolhe qual rascunho vai pro ar.

```
pasta de fotos ──► index ──► índice (cor, brilho, tags e clima pelo Claude)
                                 │
música ──► batidas ─────────► make ──► drafts/  (3 opções, por exemplo)
                                          │
                     você escolhe e posta no app ──► posted  (não repete fotos)
```

## Funcionalidades

- **Cortes no ritmo**: detecta o BPM e as batidas da música e corta a cada N batidas
- **Fotos com movimento**: zoom lento com pan nas fotos (efeito Ken Burns), alternando entre aproximar e afastar
- **Vídeos também**: pega o trecho do meio de cada clipe e recorta pra vertical
- **Seleção por clima** (opcional, com Claude): "fim de tarde melancólico", "caos urbano", "nada a ver de propósito"
- **Legendas na tela** (opcional, com Claude): frases curtas que formam um pensamento ao longo do reel
- **Sem IA também funciona**: ordena por transição de cor (`flow`), por contraste ou aleatório
- **Não repete fotos**: as fotos de reels já postados ficam de fora dos próximos
- **Várias opções por vez**: gera N rascunhos diferentes, sem fotos em comum entre eles

## Requisitos

- Python 3.10 ou mais novo
- Opcional: uma chave da [API da Anthropic](https://console.anthropic.com/) para as etapas com IA

O ffmpeg já vem junto com o MoviePy, não precisa instalar à parte.

## Instalação

```bash
git clone https://github.com/mumiavini/auto-reels
cd auto-reels
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Para usar a IA, defina a chave como variável de ambiente:

```bash
export ANTHROPIC_API_KEY=sk-ant-...      # Windows (PowerShell): $env:ANTHROPIC_API_KEY="sk-ant-..."
```

## Uso

### 1. Indexar o banco de fotos

```bash
python -m autoreels index ~/Fotos/insta          # só cor e brilho
python -m autoreels index ~/Fotos/insta --ai     # + descrição, tags e clima pelo Claude
```

**Fotos no Google Drive**: instale o [Google Drive para computador](https://www.google.com/drive/download/) e aponte para a pasta sincronizada (ex.: `"G:\Meu Drive\Fotos JPG"` no Windows ou `~/Library/CloudStorage/GoogleDrive-<conta>/Meu Drive/Fotos JPG` no Mac).

**Tags prontas, sem API**: um arquivo `tags.json` com descrição, tags, energia e rotação feitas pelo Claude numa conversa, com as chaves no formato de caminho dentro do banco (ex.: `Fotos 2026/Segundo filme/foto-3.jpg`). Para usar:

```bash
python -m autoreels index "G:\Meu Drive\Fotos JPG" --tags tags.json
```

As fotos que já têm tags nesse arquivo não passam de novo pela IA, mesmo com `--ai`.

**Fotos grandes ou RAW**: o conector do Drive só baixa até 10 MB. O script [`tools/drive_leve.gs`](tools/drive_leve.gs) (Google Apps Script, roda no navegador) cria cópias de 2560 px em `Meu Drive/autoreels-leve/` só para a etiquetagem; as tags continuam apontando para os originais. Arquivos RAW (`.nef`, `.cr2`, `.arw`, `.dng`...) entram no banco com `pip install rawpy`. O campo `rotate` (graus no sentido anti-horário) endireita scans que ficaram deitados no arquivo.

Lê subpastas também. Formatos aceitos: `jpg`, `png`, `webp`, `heic` e `mp4`, `mov`, `m4v`. O índice fica salvo em `~/Fotos/insta/.autoreels/`, junto das fotos. Rodando de novo, só processa o que foi adicionado ou alterado.

### 2. Gerar rascunhos

```bash
# 3 opções de 15 s, a partir dos 42 s da música
python -m autoreels make ~/Fotos/insta --music musica.mp3 --start 42 --variants 3

# Claude escolhe pelo clima e escreve 3 frases curtas na tela
python -m autoreels make ~/Fotos/insta --music musica.mp3 --start 42 \
    --ai --vibe "fim de tarde melancólico, meio absurdo" --captions 3
```

Cada rascunho vai para `drafts/<data>_<vibe>_vN/`:

| Arquivo | Para quê |
|---|---|
| `reel.mp4` | Prévia com a música |
| `reel_silent.mp4` | Versão para postar (sem áudio) |
| `cover.jpg` | Capa |
| `plan.json` | Fotos usadas, tempo de cada corte, BPM, legendas e o porquê da escolha |

### 3. Postar

Suba o `reel_silent.mp4` no app do Instagram e adicione **a mesma música, começando no mesmo segundo** usado em `--start`. Os cortes continuam no ritmo, e a música é a licenciada pelo próprio Instagram, então não tem risco de o áudio ser silenciado por direitos autorais.

### 4. Marcar como usado

```bash
python -m autoreels posted drafts/20261207-162843_fim-de-tarde_v2
```

As fotos desse reel não entram mais nos próximos (a não ser com `--allow-reuse`).

## Opções do `make`

| Opção | Padrão | Descrição |
|---|---|---|
| `--music` | obrigatório | Arquivo de áudio (mp3, wav, m4a) |
| `--start` | `0` | Segundo da música onde o reel começa |
| `--duration` | `15` | Duração do reel em segundos |
| `--shot` | `0.8` | Tempo aproximado de cada foto; define quantas batidas por corte |
| `--beats-per-shot` | auto | Força um número fixo de batidas por corte |
| `--vibe` | — | Clima desejado, em texto livre |
| `--order` | `flow` | Sem IA: `flow` (transição suave de cor), `contrast` (saltos) ou `random` |
| `--ai` | — | O Claude escolhe e ordena as fotos |
| `--captions` | `0` | Número de frases na tela (precisa de `--ai`) |
| `--variants` | `1` | Quantos rascunhos diferentes gerar |
| `--allow-reuse` | — | Permite fotos já postadas |
| `--seed` | aleatório | Fixa o resultado para poder reproduzir |
| `--fps` | `30` | Quadros por segundo |
| `--out` | `drafts` | Pasta de saída |

### Modelos da IA

| Variável de ambiente | Padrão | Etapa |
|---|---|---|
| `AUTOREELS_TAG_MODEL` | `claude-haiku-5-5` | Etiquetar cada foto (uma chamada com imagem por foto, só na primeira indexação) |
| `AUTOREELS_CURATE_MODEL` | `claude-sonnet-5-5` | Escolher a sequência e escrever as legendas (uma chamada só com texto por rascunho) |

## Como funciona

```
autoreels/
├── bank.py     # varre a pasta, corrige a rotação do celular, calcula brilho, saturação e cor dominante
├── ai.py       # tagging com visão e curadoria com o Claude
├── curate.py   # seleção e ordenação sem IA, pré-filtro antes da IA
├── beats.py    # BPM e batidas com librosa, define onde cortar
├── render.py   # Ken Burns, recorte 9:16, legendas, exporta H.264 + versão sem áudio
└── cli.py      # comandos index / make / posted
```

1. **Indexação**: cada foto ganha atributos de cor. Com `--ai`, o Claude recebe uma miniatura e devolve uma descrição curta, de 6 a 10 tags (assunto, luz, clima) e um nível de "energia", de calmo a caótico.
2. **Cortes**: o `librosa` detecta as batidas a partir de `--start`. O número de batidas por corte é escolhido para cada foto durar cerca de `--shot` segundos. Músicas sem batida clara caem em cortes fixos de 1,5 s.
3. **Seleção**: o número de cortes define quantas fotos entram. Sem IA, o script prioriza fotos cujas tags ou nome combinam com o `--vibe` e ordena por proximidade de cor. Com IA, ele pré-seleciona umas 80 candidatas (ou 4× o número de cortes, se for maior) e manda só o catálogo em texto para o Claude montar uma sequência com começo, meio e fim.
4. **Montagem**: as fotos são recortadas para cobrir 1080×1920 sem bordas pretas, com zoom e pan suaves. Os vídeos usam o trecho do meio. As legendas entram em branco com contorno preto, no terço inferior.

## Problemas comuns

| Problema | Solução |
|---|---|
| `Only N unused shots left` | Adicione fotos, diminua `--duration`, aumente `--shot` ou use `--allow-reuse` |
| Fotos `.heic` ignoradas | `pip install pillow-heif` |
| Cortes fora do ritmo no app | Confira se a música começa no mesmo segundo do `--start` |
| Cortes rápidos demais | Aumente `--shot` (ex.: `1.2`) ou use `--beats-per-shot 4` |
| `--ai needs ANTHROPIC_API_KEY` | Defina a variável de ambiente (veja Instalação) |

## Próximos passos

- [ ] Puxar fotos direto do Google Drive ou Google Photos
- [ ] Busca por similaridade com embeddings (CLIP) em vez de tags
- [ ] Transições na batida forte (flash, whip pan) e velocidade variável nos vídeos
- [ ] Interface simples (Streamlit) para comparar os rascunhos lado a lado
- [ ] Geração semanal agendada de rascunhos
