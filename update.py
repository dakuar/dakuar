"""Genera dark_mode.svg y light_mode.svg con profile.json y la API de GitHub.

Uso: python update.py
Lee el token de la variable GH_TOKEN. Solo usa la biblioteca estándar.
"""

import datetime as dt
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).parent
API = "https://api.github.com/graphql"

# Un intento y tres reintentos. Las esperas son 1 s, 2 s y 4 s.
GRAPHQL_ATTEMPTS = 4
GRAPHQL_REQUESTS = 0

# Medidas en caracteres. STATS_LEFT + 3 + STATS_RIGHT debe ser igual a WIDTH.
# La columna izquierda cabe «Repos» con Contributed de 3 cifras; la derecha, números de 6 cifras.
WIDTH = 58
STATS_LEFT = 34
STATS_RIGHT = 21

# Límites de altura de la tarjeta (R6).
MAX_LINES = 25
MIN_HEIGHT = 350

# Medidas en píxeles.
CHAR_W = 9.6
LINE_H = 20
TEXT_X = 390
TEXT_Y = 45
SVG_W = 975
# Nested <svg> on the 975×350 card: x, y, width, height.
# Same numbers as banner/build.py PLACEMENT. This file does not import it.
PLACEMENT = (-513.0462, 22, 1147.5, 306)
# Clip that keeps the scene left of the text: x, y, width, height, rx.
# Same numbers as banner/build.py SLOT.
SLOT = (16, 22, 356, 306, 8)
REF_HEIGHT = 350  # card height PLACEMENT and SLOT were measured for.


def _num(value):
    value = round(value, 4)
    return int(value) if value == int(value) else value


def scene_placement(height):
    """(x, y, width, height) of the nested scene svg for a card of the given height.

    Uniform scale s = (H - 44) / 260, so width/height stays 975/260 and the
    scene bottom stays on the ground line at y = H - 22.
    """
    if height == REF_HEIGHT:
        return PLACEMENT
    s = (height - 44) / 260
    return (_num(194 - 600.76 * s), 22, _num(975 * s), height - 44)


def slot(height):
    """(x, y, width, height, rx) of the clip rect for a card of the given height."""
    if height == REF_HEIGHT:
        return SLOT
    return (16, 22, 356, height - 44, 8)
TITLE = (
    "Torre de la Catedral de Panamá Viejo en arte ASCII con un gato que toma café, "
    "junto a la ficha de dakuar con formato de neofetch: enfoque, web, correo, "
    "lenguajes, librerías de Python, librerías cuánticas, pasatiempos y estadísticas de GitHub (repos, estrellas, "
    "seguidores, commits, pull requests y lenguajes principales)."
)

THEMES = {
    "dark_mode.svg": {
        "bg": "#161b22",
        "text": "#c9d1d9",
        "key": "#ffa657",
        "value": "#a5d6ff",
        "cc": "#616e7f",
        "add": "#3fb950",
        "del": "#f85149",
        "scene": "banner/escena-oscuro.svg",
    },
    "light_mode.svg": {
        "bg": "#f6f8fa",
        "text": "#24292f",
        "key": "#953800",
        "value": "#0a3069",
        "cc": "#a8b3c1",
        "add": "#1a7f37",
        "del": "#cf222e",
        "scene": "banner/escena-claro.svg",
    },
}

# El id no puede usarse como argumento en la misma selección, así que va aparte.
USER_ID_QUERY = """
query($login: String!) {
  user(login: $login) {
    id
  }
}
"""

# Una página de repos propios. history.totalCount no pide nodos ni se pagina.
USER_QUERY = """
query($login: String!, $after: String, $author: ID!, $since: GitTimestamp!) {
  user(login: $login) {
    followers { totalCount }
    repositoriesContributedTo(includeUserRepositories: false) { totalCount }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        isFork
        stargazerCount
        languages(first: 3, orderBy: {field: SIZE, direction: DESC}) {
          totalSize
          edges {
            size
            node { name }
          }
        }
        defaultBranchRef {
          target {
            ... on Commit {
              history(author: {id: $author}, since: $since) {
                totalCount
              }
            }
          }
        }
      }
    }
  }
}
"""

# Conteo de PRs abiertos y fusionados en los últimos 365 días en una sola consulta.
PR_QUERY = """
query($openQuery: String!, $mergedQuery: String!) {
  open: search(type: ISSUE, query: $openQuery, first: 0) {
    issueCount
  }
  merged: search(type: ISSUE, query: $mergedQuery, first: 0) {
    issueCount
  }
}
"""


def graphql(query, variables, token, fatal_errors=True):
    """Ejecuta una query. Ante un 5xx o un fallo de red reintenta 3 veces.

    Las esperas son 1 s, 2 s y 4 s. Cualquier estado < 500 se propaga sin
    reintentar. Si fatal_errors es False y hay errors, devuelve None.
    """
    global GRAPHQL_REQUESTS
    payload = json.dumps({"query": query, "variables": variables}).encode()
    headers = {"Authorization": f"bearer {token}", "User-Agent": "profile-readme"}
    last_error = None
    for attempt in range(GRAPHQL_ATTEMPTS):
        GRAPHQL_REQUESTS += 1
        request = urllib.request.Request(API, data=payload, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = json.load(response)
        except urllib.error.HTTPError as error:
            error.close()
            if error.code < 500:
                raise
            last_error = error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            last_error = error
        else:
            if body.get("errors"):
                if not fatal_errors:
                    return None
                sys.exit(f"La API de GitHub devolvió un error: {body['errors'][0]['message']}")
            return body["data"]
        if attempt + 1 < GRAPHQL_ATTEMPTS:
            time.sleep(2**attempt)
    raise last_error


def commit_since(now):
    return (now - dt.timedelta(days=365)).strftime("%Y-%m-%dT%H:%M:%SZ")


def history_count(repo):
    # Un fork no es código propio. Un repo vacío no tiene rama por defecto.
    if not repo or repo.get("isFork"):
        return 0
    ref = repo.get("defaultBranchRef")
    target = ref.get("target") if ref else None
    history = target.get("history") if target else None
    if not history:
        return 0
    total = history.get("totalCount")
    return total if isinstance(total, int) else 0


def warn_missing(field):
    print(f"Aviso: falta {field}, se omite", file=sys.stderr)


def fetch_stats(login, token, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    since = commit_since(now)
    since_date = since[:10]
    user = graphql(USER_ID_QUERY, {"login": login}, token)["user"]
    if user is None:
        sys.exit(f"El usuario {login} no existe.")
    # Commits (12m): commits del autor en la rama por defecto de cada repo
    # propio que no es fork, en los últimos 365 días. Los privados entran
    # cuando el token puede leer el repo. Repos sigue contando los forks.
    author = user["id"]
    commits = 0
    repos = None
    after = None
    first_page = True
    followers = None
    contributed = None
    stars_sum = 0
    saw_non_fork = False
    saw_stars = False
    lang_bytes = {}
    lang_total = 0
    while True:
        page_user = graphql(
            USER_QUERY,
            {"login": login, "after": after, "author": author, "since": since},
            token,
        )["user"]
        if page_user is None:
            sys.exit(f"El usuario {login} no existe.")
        if first_page:
            followers_obj = page_user.get("followers")
            followers = followers_obj.get("totalCount") if isinstance(followers_obj, dict) else None
            contributed_obj = page_user.get("repositoriesContributedTo")
            contributed = (
                contributed_obj.get("totalCount") if isinstance(contributed_obj, dict) else None
            )
            first_page = False
        page = page_user.get("repositories")
        if not isinstance(page, dict):
            break
        if page.get("totalCount") is not None:
            repos = page["totalCount"]
        for repo in page.get("nodes") or []:
            commits += history_count(repo)
            if not repo or repo.get("isFork"):
                continue
            saw_non_fork = True
            sc = repo.get("stargazerCount")
            if sc is not None:
                stars_sum += sc
                saw_stars = True
            langs = repo.get("languages")
            if isinstance(langs, dict):
                total_size = langs.get("totalSize")
                if isinstance(total_size, (int, float)) and total_size > 0:
                    lang_total += total_size
                for edge in langs.get("edges") or []:
                    if not isinstance(edge, dict):
                        continue
                    node = edge.get("node")
                    name = node.get("name") if isinstance(node, dict) else None
                    size = edge.get("size")
                    if name and isinstance(size, (int, float)) and size > 0:
                        lang_bytes[name] = lang_bytes.get(name, 0) + size
        page_info = page.get("pageInfo") or {}
        after = page_info.get("endCursor")
        # Corta si no hay cursor siguiente para evitar bucle infinito.
        if not page_info.get("hasNextPage") or not after:
            break

    stars = stars_sum if saw_stars else (0 if not saw_non_fork else None)
    if lang_bytes and lang_total > 0:
        top = sorted(lang_bytes.items(), key=lambda item: (-item[1], item[0]))[:3]
        languages = [(name, round(size * 100 / lang_total)) for name, size in top]
    else:
        languages = None

    pr_data = graphql(
        PR_QUERY,
        {
            "openQuery": f"author:{login} type:pr created:>={since_date} is:open",
            "mergedQuery": f"author:{login} type:pr created:>={since_date} is:merged",
        },
        token,
        fatal_errors=False,
    )
    open_obj = pr_data.get("open") if isinstance(pr_data, dict) else None
    merged_obj = pr_data.get("merged") if isinstance(pr_data, dict) else None
    prs_open = open_obj.get("issueCount") if isinstance(open_obj, dict) else None
    prs_merged = merged_obj.get("issueCount") if isinstance(merged_obj, dict) else None

    for field, value in (
        ("repos", repos),
        ("contributed", contributed),
        ("followers", followers),
        ("stars", stars),
        ("languages", languages),
        ("prs_open", prs_open),
        ("prs_merged", prs_merged),
    ):
        if value is None:
            warn_missing(field)

    return {
        "repos": repos,
        "contributed": contributed,
        "stars": stars,
        "commits": commits,
        "followers": followers,
        "prs_open": prs_open,
        "prs_merged": prs_merged,
        "languages": languages,
    }


# Una línea es una lista de segmentos (clase CSS, texto). None es una línea vacía.


def row(key, value, width=WIDTH, prefix=". "):
    fixed = len(prefix) + len(key) + 3
    max_value = width - fixed - 2
    if len(value) > max_value:
        value = value[: max_value - 2] + ".."
    dots = "." * (width - fixed - len(value))
    return [("cc", prefix), ("key", key), ("cc", f": {dots} "), ("value", value)]


def rule(title):
    return [("text", f"{title} " + "─" * (WIDTH - len(title) - 1))]


def format_languages(languages):
    """Formatea hasta 3 lenguajes sin truncar; quita del final si no cabe."""
    if not languages:
        return None
    max_value = WIDTH - (len(". ") + len("Top Languages") + 3) - 2
    parts = [f"{name} {pct}%" for name, pct in languages[:3]]
    while parts and len(", ".join(parts)) > max_value:
        parts.pop()
    return ", ".join(parts) if parts else None


def stats_lines(stats):
    separator = [("text", " | ")]
    lines = []
    repos = stats.get("repos")
    stars = stats.get("stars")
    contributed = stats.get("contributed")
    if repos is not None:
        repos_value = (
            str(repos)
            if contributed is None
            else f"{repos} {{Contributed: {contributed}}}"
        )
        repos_line = row("Repos", repos_value, STATS_LEFT)
        if stars is not None:
            repos_line += separator + row("Stars", str(stars), STATS_RIGHT, "")
        lines.append(repos_line)
    elif stars is not None:
        lines.append(row("Stars", str(stars)))

    commits = stats.get("commits")
    followers = stats.get("followers")
    if commits is not None:
        commits_line = row("Commits (12m)", str(commits), STATS_LEFT)
        if followers is not None:
            commits_line += separator + row("Followers", str(followers), STATS_RIGHT, "")
        lines.append(commits_line)
    elif followers is not None:
        lines.append(row("Followers", str(followers)))

    prs_open = stats.get("prs_open")
    prs_merged = stats.get("prs_merged")
    if prs_open is not None and prs_merged is not None:
        lines.append(row("Pull Requests (12m)", f"{prs_open} open / {prs_merged} merged"))

    lang_text = format_languages(stats.get("languages"))
    if lang_text is not None:
        lines.append(row("Top Languages", lang_text))
    return lines


def require_email(profile):
    email = profile.get("email")
    if not isinstance(email, str) or not email.strip():
        print("Falta el email en profile.json. No se escribe la ficha.", file=sys.stderr)
        sys.exit(1)
    return email.strip()


def build_lines(profile, stats):
    email = require_email(profile)
    lines = [rule(f"{profile['login']}@github")]
    for section in profile["sections"]:
        if section.get("title"):
            lines += [None, rule(f"- {section['title']}")]
        for entry in section["rows"]:
            if entry is None:
                lines.append([("cc", ".")])
                continue
            lines.append(row(entry[0], entry[1]))
            if entry[0] == "Web":
                lines.append(row("Email", email))
    return lines + [None, rule("- GitHub Stats")] + stats_lines(stats)


def die(message):
    print(message, file=sys.stderr)
    sys.exit(1)


def line_count(lines) -> int:
    """Devuelve el número de líneas de la ficha, incluidas las vacías (None)."""
    return len(lines)


def card_height(n) -> int:
    """Calcula la altura de la tarjeta para n líneas (mínimo 350, máximo n=25)."""
    if n > MAX_LINES:
        die(f"Demasiadas líneas ({n}): el máximo permitido es {MAX_LINES}.")
    return max(MIN_HEIGHT, 70 + LINE_H * n)


def place_scene(text, height=REF_HEIGHT):
    """Rewrite only the root opening tag. The rest of the file stays as text."""
    start = text.find("<svg")
    end = text.find(">", start) if start >= 0 else -1
    if start < 0 or end < 0:
        die("El fragmento no tiene raíz svg.")
    tag = re.sub(r'\s+(?:x|y|width|height)="[^"]*"', "", text[start : end + 1])
    x, y, width, scene_h = scene_placement(height)
    tag = "<svg" + f' x="{x}" y="{y}" width="{width}" height="{scene_h}"' + tag[len("<svg") :]
    return text[:start] + tag + text[end + 1 :]


def read_scene(path, height=REF_HEIGHT):
    if not path.is_file():
        die(f"Falta el fragmento de la escena: {path}")
    text = path.read_text(encoding="utf-8")
    if text.startswith("\ufeff"):
        text = text[1:]
    lead = text.lstrip()
    if lead.startswith("<?xml"):
        end = lead.find("?>")
        if end < 0:
            die(f"XML inválido en {path}")
        text = lead[end + 2 :].lstrip()
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        die(f"XML inválido en {path}: {error}")
    if root.tag.rsplit("}", 1)[-1] != "svg" or root.get("viewBox") != "0 0 975 260":
        die(f"El fragmento {path} no es un svg con viewBox 0 0 975 260.")
    return place_scene(text, height)


def text_fit(text, font_size=16):
    # CHAR_W is the advance of DejaVu Sans Mono at 16px. textLength keeps the line whole.
    length = round(len(text) * CHAR_W * font_size / 16)
    return f' textLength="{length}" lengthAdjust="spacing"'


def render(lines, theme, stamp):
    height = card_height(line_count(lines))
    text_w = round(WIDTH * CHAR_W)
    scene = read_scene(ROOT / theme["scene"], height)
    sx, sy, sw, sh, sr = slot(height)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" xml:space="preserve" width="{SVG_W}" height="{height}" '
        f'viewBox="0 0 {SVG_W} {height}" role="img" aria-labelledby="card-title" '
        f'font-family="ui-monospace,SFMono-Regular,Consolas,\'Liberation Mono\',Menlo,monospace" font-size="16">',
        f"<title id=\"card-title\">{escape(TITLE)}</title>",
        "<style>"
        f"text{{white-space:pre;fill:{theme['text']}}}"
        + "".join(f".{name}{{fill:{theme[name]}}}" for name in ("key", "value", "cc", "add", "del"))
        + "</style>",
        "<defs>",
        f'<clipPath id="slot"><rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="{sr}"/></clipPath>',
        "</defs>",
        f'<rect width="{SVG_W}" height="{height}" rx="15" fill="{theme["bg"]}"/>',
        '<g clip-path="url(#slot)">',
        scene.rstrip("\n"),
        "</g>",
    ]
    for index, line in enumerate(lines):
        if line is None:
            continue
        # textLength fija el ancho de la línea. Así el borde derecho queda alineado con cualquier fuente.
        content = "".join(part for _, part in line)
        spans = "".join(f'<tspan class="{cls}">{escape(part)}</tspan>' for cls, part in line)
        out.append(
            f'<text x="{TEXT_X}" y="{TEXT_Y + index * LINE_H}"{text_fit(content)}>{spans}</text>'
        )
    out.append(
        f'<text x="{TEXT_X + text_w}" y="{height - 10}" font-size="10" text-anchor="end" class="cc"'
        f'{text_fit(stamp, 10)}>{escape(stamp)}</text>'
    )
    out.append("</svg>")
    return "\n".join(out) + "\n"


def write_cards(cards):
    """Write every card to a temp file, then replace both. A failure before that writes nothing."""
    temps = []
    try:
        for path, text in cards:
            fd, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            temps.append((path, name))
        for path, name in temps:
            os.replace(name, path)
    except BaseException:
        for _path, name in temps:
            try:
                os.unlink(name)
            except OSError:
                pass
        raise


def main():
    global GRAPHQL_REQUESTS
    GRAPHQL_REQUESTS = 0
    token = os.environ.get("GH_TOKEN")
    if not token:
        sys.exit("Falta el token. Define la variable GH_TOKEN.")
    profile = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    # Antes de la API y de escribir: sin email no se genera la ficha.
    require_email(profile)
    now = dt.datetime.now(dt.timezone.utc)
    stats = fetch_stats(profile["login"], token, now=now)
    lines = build_lines(profile, stats)
    card_height(line_count(lines))
    stamp = f"Updated {now:%b} {now.day}, {now.year} {now:%H:%M} UTC"
    cards = [(ROOT / filename, render(lines, theme, stamp)) for filename, theme in THEMES.items()]
    write_cards(cards)
    print(json.dumps(stats))
    print(f"graphql requests: {GRAPHQL_REQUESTS}")


if __name__ == "__main__":
    main()
