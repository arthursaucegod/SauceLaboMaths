import json
import os
import re
import time
import unicodedata

# Comme index.html, les JSON et les dossiers 2010..2026 sont dans le même dossier :
DOSSIER_RACINE = "."
DOSSIER_HORS_CIBLE = "_hors_cible"
FICHIER_SORTIE_JSON = "exercices_index.json"

CENTRES_CONNUS = [
    "amerique_du_nord",
    "amerique_nord",
    "amerique_du_sud",
    "centres_etrangers",
    "etrangers",
    "la_reunion",
    "reunion",
    "nouvelle_caledonie",
    "caledonie",
    "polynesie",
    "pondichery",
    "metropole",
    "antilles_guyane",
    "antilles",
    "guyane",
    "asie",
    "liban",
    "japon",
    "mayotte",
]

MOTS_BRUIT = {
    "corrige", "corrigé", "corr", "correction", "sujet", "sujets",
    "apmep", "bac", "baccalaureat", "série", "serie", "terminale",
    "spe", "specialite", "spécialité", "obligatoire", "enseignement",
    "janvier", "fevrier", "février", "mars", "avril", "mai", "juin",
    "juillet", "aout", "août", "septembre", "octobre", "novembre", "decembre", "décembre",
    "rattrapage", "secours", "remplacement", "dv", "dm", "devoir", "exercices", "exercice",
    "hors", "baaj", "1re", "premiere", "première", "techno", "technologique", "anticipe", "anticipé",
}

THEMES_REGLES = {
    "Continuité": [
        r"\bcontinu(?:e|ité|es)\b",
        r"\bvaleurs intermédiaires\b",
        r"\btvi\b",
        r"\bcorollaire\b.*\bintermédiaires\b",
    ],
    "Dérivation & Convexité": [
        r"\bdériv(?:er|ée|able|ation)\b|f'[_a-zA-Z0-9]*",
        r"\bvariations?\b|\bcroissante\b|\bdécroissante\b",
        r"\btangente\b",
        r"\bconvexe\b|\bconcave\b|\binflexion\b",
    ],
    "Exponentielle & Limites": [
        r"\bexponentielle\b|\\exp\b|\\text\{e\}\^\{?[^i}\n]*x",
        r"\\lim\b|\basymptote\b|\blimite\b",
    ],
    "Logarithme": [
        r"\blogarithme\b",
        r"\\ln\b|\bln\s*\(",
    ],
    "Intégration & Primitives": [
        r"\bprimitive\b|\\int\b|\bintégral(?:e|es)\b|\bvaleur moyenne\b",
    ],
    "Suites": [
        r"\bsuite\s*\(?u|\bsuite\s*\(?v|\bsuites\b|\(u_\{?n\}?\)",
        r"\brécurrence\b",
        r"\barithmétique\b|\bgéométrique\b",
    ],
    "Loi binomiale & Variables aléatoires": [
        r"\bbinomiale\b|\\cal\s*\{?B\}?|\\mathcal\{B\}",
        r"\bvariable aléatoire\b|\bprobabilité\b|p\s*\(",
        r"\bespérance\b|\bvariance\b|\bécart[- ]type\b",
        r"\bconcentration\b|\bgrands nombres\b",
    ],
    "Combinatoire & Dénombrement": [
        r"\bdénombr(?:er|ement)\b",
        r"\bcombinaison\b|\barrangement\b|\bpermutation\b",
        r"\\binom|\bparmi\b",
        r"\bprincipe multiplicatif\b",
    ],
    "Algorithmique & Python": [
        r"\bpython\b|\balgorithme\b|\binstruction\b",
        r"\bdef\s+\w+\s*\(|\bwhile\b|\bfor\s+\w+\s+in\b",
        r"\bdichotomie\b|\bbalayage\b|\bseuil\b",
    ],
    "Géométrie dans l'espace": [
        r"\bplan\s*\([A-Z]+\)|\bvecteur normal\b|\bprojeté orthogonal\b",
        r"\\vect\{[A-Z]{2}\}|\bproduit scalaire\b|\breprésentation paramétrique\b",
    ],
    "Nombres complexes": [
        r"\bcomplexe\b|\baffixe\b|\bmodule\b|\bargument\b|\\arg\b",
        r"\brotation\b|\bsimilitude\b|\bconjugué\b",
    ],
    "Arithmétique": [
        r"\bdivis(?:e|ible|eur|ion)\b|\bpremiers? entre eux\b|\bgauss\b|\bézout\b|\bbezout\b|\bcongru\b|\bpgcd\b|\bppcm\b",
    ],
}

INDICES_HORS_PROGRAMME = [
    r"\bcomplexe\b|\baffixe\b|\bargument\b|\\arg\b|\bconjugué\b",
    r"\bdivis(?:e|ible|eur|ion)\b|\bpremiers? entre eux\b|\bgauss\b|\bézout\b|\bbezout\b|\bcongru\b|\bpgcd\b",
    r"\bsimilitude\b",
    r"\bloi normale\b|\bgaussienne\b|\bloi exponentielle\b|\bloi uniforme\b",
    r"\bmatrice\b|\bmatrices\b|\binversible\b",
    r"\bintervalle de fluctuation\b|\bintervalle de confiance\b",
]


def normaliser_texte_ascii(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte)
    texte = "".join(ch for ch in texte if not unicodedata.combining(ch))
    return texte.lower()


def contient_mot_anticipe_ou_premiere(texte: str) -> bool:
    """Détecte 'anticipé' / 'anticipe', '1re', 'première' / 'premiere', techno, devoirs, etc."""
    norm = re.sub(r"[^a-z0-9]+", "_", normaliser_texte_ascii(texte))
    return bool(
        re.search(
            r"(?:^|_)(?:anticipe|1re|premiere|techno|technologique|sti2d|stmg|stl|st2s|stav|dv|dm|devoir|brevet)(?:_|$)",
            norm,
        )
    )


def extraire_texte_pdf_si_present(chemin_tex: str) -> str:
    """Si un .pdf correspondant existe (même chemin ou dans sujets/corriges), en extrait le texte."""
    candidats = [
        re.sub(r"\.tex$", ".pdf", chemin_tex, flags=re.IGNORECASE),
        re.sub(r"([/\\])corriges([/\\])", r"\1sujets\2", re.sub(r"\.tex$", ".pdf", chemin_tex, flags=re.IGNORECASE), flags=re.IGNORECASE),
        re.sub(r"([/\\])sujets([/\\])", r"\1corriges\2", re.sub(r"\.tex$", ".pdf", chemin_tex, flags=re.IGNORECASE), flags=re.IGNORECASE),
    ]
    for pdf_path in candidats:
        if not os.path.isfile(pdf_path):
            continue
        try:
            from pypdf import PdfReader
            reader = PdfReader(pdf_path)
            morceaux = [page.extract_text() or "" for page in reader.pages[:4]]
            return "\n".join(morceaux)
        except Exception:
            # Secours binaire léger si pypdf échoue sur un PDF encodé
            try:
                with open(pdf_path, "rb") as fb:
                    brut = fb.read(250_000)
                return brut.decode("latin-1", errors="ignore")
            except Exception:
                continue
    return ""


def extraire_infos_fichier(nom_fichier: str, annee: int) -> tuple[str, str, str]:
    base = os.path.splitext(nom_fichier)[0]
    norm = normaliser_texte_ascii(base)
    norm_tokens = re.sub(r"[^a-z0-9]+", "_", norm).strip("_")

    centre_trouve = ""
    for centre in CENTRES_CONNUS:
        if re.search(rf"(?:^|_){centre}(?:_|$)", norm_tokens):
            if centre == "amerique_du_nord":
                centre_trouve = "amerique_nord"
            elif centre == "nouvelle_caledonie":
                centre_trouve = "caledonie"
            elif centre == "reunion":
                centre_trouve = "la_reunion"
            else:
                centre_trouve = centre
            break

    tokens = [
        t
        for t in norm_tokens.split("_")
        if t
        and t != str(annee)
        and not re.fullmatch(r"\d{1,2}", t)
        and t not in MOTS_BRUIT
        and t != "s"
        and len(t) > 1
    ]

    if centre_trouve:
        cle_precise = f"{centre_trouve}_{annee}"
        centre_affiche = f"{centre_trouve.replace('_', ' ').title()} {annee}"
    else:
        cle_precise = ("_".join(tokens[:3]) + f"_{annee}") if tokens else f"bac_{annee}"
        mots_propres = [t.capitalize() for t in tokens[:3]]
        centre_affiche = (
            f"Baccalauréat {' '.join(mots_propres)} {annee}"
            if mots_propres
            else f"Baccalauréat {annee}"
        )

    return cle_precise, centre_trouve, centre_affiche


def lire_tex(chemin: str) -> str:
    for enc in ("utf-8", "latin-1", "cp1252"):
        try:
            with open(chemin, "r", encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    with open(chemin, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def convertir_tabular_en_html(texte: str) -> str:
    def remplacer_table(match: re.Match) -> str:
        corps_tab = match.group(1)
        corps_tab = re.sub(r"^\s*\{[^}]*\}", "", corps_tab).strip()
        corps_tab = re.sub(r"\\hline|\\cline\{[^}]+\}|\\toprule|\\midrule|\\bottomrule", "", corps_tab)
        lignes_brutes = re.split(r"\\\\(?:\s*\[[^\]]*\])?", corps_tab)
        lignes_html = []
        for idx_l, l in enumerate(lignes_brutes):
            l = l.strip()
            if not l:
                continue
            cellules = [c.strip() for c in l.split("&")]
            tag = "th" if idx_l == 0 else "td"
            cls = (
                "px-3 py-2 border border-slate-300 bg-slate-100 font-semibold text-left text-xs"
                if tag == "th"
                else "px-3 py-2 border border-slate-200 text-xs"
            )
            tds = "".join(f'<{tag} class="{cls}">{c}</{tag}>' for c in cellules)
            lignes_html.append(f"<tr>{tds}</tr>")
        if not lignes_html:
            return ""
        return (
            '<div class="overflow-x-auto my-3">'
            '<table class="min-w-full border-collapse border border-slate-200 bg-white rounded-lg">'
            f"<tbody>{''.join(lignes_html)}</tbody>"
            "</table></div>"
        )

    return re.sub(
        r"\\begin\{tabular\*?\}(.*?)\\end\{tabular\*?\}",
        remplacer_table,
        texte,
        flags=re.DOTALL,
    )


def convertir_enumerate_en_html(texte: str) -> str:
    def remplacer_bloc(match: re.Match) -> str:
        interieur = match.group(1)
        items = re.split(r"\\item\b", interieur)
        intro = items[0].strip()
        puces = [it.strip() for it in items[1:] if it.strip()]
        if not puces:
            return interieur
        lis = "\n".join(f"<li>{p}</li>" for p in puces)
        prefixe = f"<p>{intro}</p>\n" if intro else ""
        return f'{prefixe}<ol class="list-decimal pl-6 space-y-1.5 my-2">\n{lis}\n</ol>'

    ancien = None
    courant = texte
    while ancien != courant:
        ancien = courant
        courant = re.sub(
            r"\\begin\{enumerate\}(?:\\[a-zA-Z]+)?((?:(?!\\begin\{enumerate\}).)*?)\\end\{enumerate\}",
            remplacer_bloc,
            courant,
            flags=re.DOTALL,
        )
    return courant


def nettoyer_latex_pour_web(contenu: str) -> str:
    contenu = re.sub(
        r"\\begin\{(?:pspicture|tikzpicture)\*?\}.*?\\end\{(?:pspicture|tikzpicture)\*?\}",
        r'\n<div class="my-3 p-3 rounded-xl bg-slate-100 border border-dashed border-slate-300 text-xs text-slate-600 italic">[Figure géométrique ou graphique : consulter le PDF original]</div>\n',
        contenu,
        flags=re.DOTALL,
    )
    contenu = convertir_tabular_en_html(contenu)
    contenu = convertir_enumerate_en_html(contenu)

    remplacements = [
        (r"\\R\b", r"\\mathbb{R}"),
        (r"\\N\b", r"\\mathbb{N}"),
        (r"\\Z\b", r"\\mathbb{Z}"),
        (r"\\Q\b", r"\\mathbb{Q}"),
        (r"\\C\b", r"\\mathbb{C}"),
        (r"\\vect\{([^}]+)\}", r"\\overrightarrow{\1}"),
        (r"\\barre\{([^}]+)\}", r"\\overline{\1}"),
        (r"\\og\s*", "« "),
        (r"\\fg(?:\{\})?", " »"),
        (r"\\np\{([^}]+)\}", r"\1"),
        (r"\\euro\b", "€"),
        (r"\\medskip|\\bigskip|\\smallskip|\\newpage|\\hfill", " "),
        (r"\\vspace\{[^}]+\}|\\hspace\{[^}]+\}", " "),
        (r"\\(?=\s|$)", ""),
    ]
    for pat, rep in remplacements:
        contenu = re.sub(pat, rep, contenu)
    return contenu.strip()


def extraire_exercices_fichier(texte: str) -> list[dict]:
    corps = re.split(r"\\begin\{document\}", texte, maxsplit=1)[-1]
    corps = re.split(r"\\end\{document\}", corps, maxsplit=1)[0]

    en_tete = corps[:1400]
    if contient_mot_anticipe_ou_premiere(en_tete):
        return []

    motif = re.compile(
        r"(?im)^[ \t]*(?:\\begin\{flushleft\}\s*)?(?:\\(?:sub)*section\*?\{[^}]*?)?(?:\\textbf\{)?(?:\\textsc\{)?\s*exercice\s+([0-9IVX]+)\b[^\n]*",
    )
    matches = list(motif.finditer(corps))
    if not matches:
        return []

    resultats = []
    for i, m in enumerate(matches):
        num = m.group(1).strip()
        debut = m.start()
        fin = matches[i + 1].start() if i + 1 < len(matches) else len(corps)
        bloc = corps[debut:fin].strip()

        if "\\item" not in bloc and "\\begin{enumerate}" not in bloc and len(bloc) < 800:
            continue

        fenetre_debut = bloc[:350]
        if contient_mot_anticipe_ou_premiere(fenetre_debut):
            continue

        mention = ""
        if "spécialité" in fenetre_debut.lower() or "specialite" in fenetre_debut.lower():
            mention = "Spécialité"
        elif "obligatoire" in fenetre_debut.lower():
            mention = "Obligatoire"

        themes = [
            theme
            for theme, motifs in THEMES_REGLES.items()
            if any(re.search(pat, bloc, flags=re.IGNORECASE) for pat in motifs)
        ]
        hors_programme = any(
            re.search(pat, bloc, flags=re.IGNORECASE) for pat in INDICES_HORS_PROGRAMME
        )

        lignes = bloc.splitlines()
        corps_sans_titre = "\n".join(lignes[1:]).strip() if len(lignes) > 1 else bloc

        sous_titre = f"{themes[0]}" if themes else ("Spécialité" if mention == "Spécialité" else "Annales Bac")
        titre_exo = f"Exercice {num} : {sous_titre}"

        resultats.append({
            "numero": num,
            "mention": mention,
            "titre_exo": titre_exo,
            "themes": themes if themes else ["Général"],
            "hors_programme": hors_programme,
            "contenu_latex": nettoyer_latex_pour_web(corps_sans_titre),
        })

    return resultats


def generer_base() -> None:
    if not os.path.exists(DOSSIER_RACINE):
        print(f"[Erreur] Le dossier '{DOSSIER_RACINE}' est introuvable.")
        return

    fichiers_tex = []
    for dossier_actuel, sous_dossiers, noms in os.walk(DOSSIER_RACINE):
        sous_dossiers[:] = [d for d in sous_dossiers if d != DOSSIER_HORS_CIBLE and not d.startswith(".")]
        for nom in noms:
            if nom.lower().endswith(".tex"):
                fichiers_tex.append(os.path.join(dossier_actuel, nom))

    total = len(fichiers_tex)
    print(f"{total} fichier(s) .tex trouvé(s). Extraction en cours...\n")

    debut = time.time()
    sujets_map = {}
    corriges_exact_map = {}
    corriges_centre_map = {}
    ignores_hors_niveau = 0
    ignores_via_pdf = 0

    for idx, chemin in enumerate(sorted(fichiers_tex), start=1):
        if idx % 25 == 0 or idx == total:
            ecoule = time.time() - debut
            pct = idx / total * 100 if total else 100
            print(f"[{idx}/{total} - {pct:.1f}%] Traitement en cours ({ecoule:.1f}s)...")

        rel = os.path.relpath(chemin, DOSSIER_RACINE)
        parties = rel.split(os.sep)
        if len(parties) < 3 or not parties[0].isdigit():
            continue

        annee = int(parties[0])
        categorie = parties[1].lower()
        nom_fichier = parties[-1]

        if contient_mot_anticipe_ou_premiere(nom_fichier) or contient_mot_anticipe_ou_premiere(rel):
            ignores_hors_niveau += 1
            continue

        texte_pdf = extraire_texte_pdf_si_present(chemin)
        if texte_pdf and contient_mot_anticipe_ou_premiere(texte_pdf[:2500]):
            ignores_hors_niveau += 1
            ignores_via_pdf += 1
            continue

        cle_sujet, centre_trouve, centre_affiche = extraire_infos_fichier(nom_fichier, annee)
        texte = lire_tex(chemin)
        exercices = extraire_exercices_fichier(texte)

        for ex in exercices:
            cle_ex = (cle_sujet, ex["numero"], ex["mention"])
            if categorie == "corriges":
                corriges_exact_map[cle_ex] = ex["contenu_latex"]
                if centre_trouve:
                    cle_centre = (annee, centre_trouve, ex["numero"], ex["mention"])
                    corriges_centre_map.setdefault(cle_centre, []).append(ex["contenu_latex"])
            else:
                titre_affiche = f"{ex['titre_exo']} ({centre_affiche})"
                sujets_map[cle_ex] = {
                    "id": f"{cle_sujet}_ex{ex['numero']}_{ex['mention']}".strip("_"),
                    "titre": titre_affiche,
                    "titre_exo": ex["titre_exo"],
                    "annee": annee,
                    "centre": centre_affiche,
                    "cle_centre": centre_trouve,
                    "numero": ex["numero"],
                    "mention": ex["mention"],
                    "themes": ex["themes"],
                    "hors_programme": ex["hors_programme"],
                    "enonce": ex["contenu_latex"],
                    "corrige": "",
                    "fichier_source": rel.replace("\\", "/"),
                }

    base_finale = []
    assoc_exact = 0
    assoc_centre = 0

    for cle_ex, item in sujets_map.items():
        if cle_ex in corriges_exact_map:
            item["corrige"] = corriges_exact_map[cle_ex]
            assoc_exact += 1
        elif item.get("cle_centre"):
            cle_centre = (item["annee"], item["cle_centre"], item["numero"], item["mention"])
            candidats = corriges_centre_map.get(cle_centre, [])
            if len(candidats) == 1:
                item["corrige"] = candidats[0]
                assoc_centre += 1
        base_finale.append(item)

    base_finale.sort(key=lambda x: (-x["annee"], x["centre"], x["numero"]))

    with open(FICHIER_SORTIE_JSON, "w", encoding="utf-8") as f_out:
        json.dump(base_finale, f_out, ensure_ascii=False, indent=2)

    print("\n--- Génération terminée ---")
    print(f"Fichiers écartés (1ère / anticipé / techno) : {ignores_hors_niveau} (dont {ignores_via_pdf} détectés via PDF)")
    print(f"Exercices extraits (énoncés)                : {len(base_finale)}")
    print(f"Corrigés associés (clé exacte)              : {assoc_exact}")
    print(f"Corrigés associés (secours centre)          : {assoc_centre}")
    print(f"Total corrigés associés                     : {assoc_exact + assoc_centre}")
    print(f"Fichier généré                              : {FICHIER_SORTIE_JSON}")


if __name__ == "__main__":
    generer_base()
