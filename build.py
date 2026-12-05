#!/usr/bin/env python3
"""Génère le site carrière New Start dans docs/ à partir des fiches jobs/*.json.

Sorties :
  docs/index.html                 liste des offres ouvertes
  docs/offres/<ref>.html          une page par offre, avec balisage JobPosting (Google for Jobs)
  docs/feeds/talent.xml           flux pour Talent.com
  docs/feeds/jooble.xml           flux pour Jooble
  docs/feeds/jobs.xml             flux générique (Jora, Adzuna, autres agrégateurs)
  docs/sitemap.xml, docs/robots.txt

Usage : python3 build.py
"""
import html
import json
import shutil
from datetime import date
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape

ROOT = Path(__file__).parent
OUT = ROOT / "docs"
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
BASE = CFG["base_url"].rstrip("/")

PAYS = {"CA": "Canada", "US": "États-Unis", "MA": "Maroc"}
CONTRATS = {
    "fr": {"FULL_TIME": "Temps plein", "PART_TIME": "Temps partiel", "CONTRACTOR": "Contrat",
           "TEMPORARY": "Temporaire", "INTERN": "Stage"},
    "en": {"FULL_TIME": "Full-time", "PART_TIME": "Part-time", "CONTRACTOR": "Contract",
           "TEMPORARY": "Temporary", "INTERN": "Internship"},
}
TXT = {
    "fr": {"missions": "Missions", "profil": "Profil recherché", "avantages": "Avantages",
           "postuler": "Postuler", "salaire": "Salaire", "lieu": "Lieu",
           "contrat": "Contrat", "jusqu": "Candidatures jusqu'au", "ref": "Référence",
           "aide": "Le formulaire prend 2 minutes, CV en pièce jointe. Vous pouvez aussi envoyer votre CV par e-mail (référence de l'offre en objet) :",
           "toutes": "Toutes les offres", "teletravail": {"sur_site": "sur site", "hybride": "hybride",
                                                         "distance": "à distance"}},
    "en": {"missions": "Responsibilities", "profil": "Requirements", "avantages": "Benefits",
           "postuler": "Apply", "salaire": "Salary", "lieu": "Location",
           "contrat": "Employment type", "jusqu": "Apply by", "ref": "Reference",
           "aide": "The form takes 2 minutes, resume attached. You can also e-mail your resume (job reference in the subject line):",
           "toutes": "All jobs", "teletravail": {"sur_site": "on-site", "hybride": "hybrid",
                                                "distance": "remote"}},
}

CSS = """
*{box-sizing:border-box}body{margin:0;font:16px/1.6 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#1d1d1f;background:#fafaf8}
header{background:#14213d;color:#fff;padding:20px}header a{color:#fff;text-decoration:none;font-weight:700;font-size:20px}
main{max-width:760px;margin:0 auto;padding:24px 20px 64px}h1{font-size:28px;line-height:1.25;margin:8px 0 4px}
h2{font-size:19px;margin:28px 0 8px}.meta{color:#555;font-size:15px}.card{display:block;background:#fff;border:1px solid #e3e1dc;
border-radius:10px;padding:16px 18px;margin:12px 0;color:inherit;text-decoration:none}.card:hover{border-color:#14213d}
.card strong{font-size:18px}.btn{display:inline-block;background:#fca311;color:#14213d;font-weight:700;padding:12px 22px;
border-radius:8px;text-decoration:none;margin-top:20px}.note{font-size:14px;color:#555}ul{padding-left:22px}
footer{text-align:center;font-size:13px;color:#777;padding:24px}
"""


def load_jobs():
    jobs = []
    for f in sorted((ROOT / "jobs").glob("*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        if j.get("statut") != "ouverte":
            continue
        if j.get("date_fin") and j["date_fin"] < date.today().isoformat():
            continue
        jobs.append(j)
    jobs.sort(key=lambda j: j["date_publication"], reverse=True)
    return jobs


def employer(j):
    return j.get("client") or CFG["client_confidentiel"]


def recruteur():
    """Pour Google Jobs et les agrégateurs : le recruteur affiché est NewStart Career (choix d'Audrey du 01/12/2026).
    Le client reste décrit sans son nom dans le texte de l'offre."""
    return CFG.get("recruteur") or CFG["nom"]


def org_jsonld():
    o = {"@type": "Organization", "name": recruteur()}
    if CFG.get("site_officiel"):
        o["sameAs"] = CFG["site_officiel"]
    o["logo"] = f"{BASE}/logo.jpg"
    return o


def url(j):
    return f"{BASE}/offres/{j['ref']}.html"


def lieu(j):
    parts = [j.get("ville"), j.get("region"), PAYS.get(j["pays"], j["pays"])]
    return ", ".join(p for p in parts if p)


def salaire(j):
    if not j.get("salaire_min"):
        return ""
    unite = {"YEAR": "/an", "MONTH": "/mois", "HOUR": "/h"} if j["langue"] == "fr" else {"YEAR": "/yr", "MONTH": "/mo", "HOUR": "/hr"}
    s = f"{j['salaire_min']:,}".replace(",", " ")
    if j.get("salaire_max"):
        s += " – " + f"{j['salaire_max']:,}".replace(",", " ")
    return f"{s} {j['devise']}{unite.get(j.get('salaire_unite', 'YEAR'), '')}"


def salaire_affiche(j):
    """Montant chiffré, sinon texte libre (texte libre) ; jamais dans les flux."""
    return salaire(j) or j.get("salaire_texte", "")


def description_html(j):
    t = TXT[j["langue"]]
    out = [f"<p>{html.escape(j['resume'])}</p>"]
    for key in ("missions", "profil", "avantages"):
        if j.get(key):
            items = "".join(f"<li>{html.escape(x)}</li>" for x in j[key])
            out.append(f"<h2>{t[key]}</h2><ul>{items}</ul>")
    return "".join(out)


def jsonld(j):
    data = {
        "@context": "https://schema.org/",
        "@type": "JobPosting",
        "title": j["titre"],
        "description": description_html(j),
        "identifier": {"@type": "PropertyValue", "name": CFG["nom"], "value": j["ref"]},
        "datePosted": j["date_publication"],
        "employmentType": j["contrat"],
        "hiringOrganization": org_jsonld(),
        "jobLocation": {"@type": "Place", "address": {
            "@type": "PostalAddress", "addressLocality": j.get("ville", ""),
            "addressRegion": j.get("region", ""), "addressCountry": j["pays"]}},
        "directApply": False,
    }
    adr = data["jobLocation"]["address"]
    if j.get("code_postal"):
        adr["postalCode"] = j["code_postal"]
    if j.get("adresse"):
        adr["streetAddress"] = j["adresse"]
    if j.get("date_fin"):
        data["validThrough"] = j["date_fin"] + "T23:59"
    if j.get("teletravail") == "distance":
        data["jobLocationType"] = "TELECOMMUTE"
        data["applicantLocationRequirements"] = {"@type": "Country", "name": j["pays"]}
    if j.get("salaire_min"):
        value = {"@type": "QuantitativeValue", "unitText": j.get("salaire_unite", "YEAR")}
        if j.get("salaire_max"):
            value.update(minValue=j["salaire_min"], maxValue=j["salaire_max"])
        else:
            value["value"] = j["salaire_min"]
        data["baseSalary"] = {"@type": "MonetaryAmount", "currency": j["devise"], "value": value}
    return json.dumps(data, ensure_ascii=False, indent=2).replace("</", "<\\/")


def mailto(j):
    subject = f"Candidature {j['ref']} - {j['titre']}"
    return f"mailto:{CFG['email_candidatures']}?subject={quote(subject)}"


def postuler(j):
    """Formulaire de candidature de l'appli (remplace l'e-mail, décision du 29/11), provenance « site » notée."""
    chemin = "postuler" if j["langue"] == "fr" else "apply"
    return f"{BASE}/{chemin}?src=site&ref={quote(str(j.get('besoin') or j['ref']))}"


def page(title, body, lang="fr", head_extra="", desc=""):
    return f"""<!DOCTYPE html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc)}">
<style>{CSS}</style>{head_extra}</head>
<body><header><a href="{BASE}/">{html.escape(CFG['nom'])}</a></header>
<main>{body}</main><footer>{html.escape(CFG['nom'])} · {date.today().year}</footer></body></html>
"""


def job_page(j):
    t = TXT[j["langue"]]
    meta = [f"<b>{t['lieu']}</b> : {html.escape(lieu(j))}"
            + (f" ({t['teletravail'][j['teletravail']]})" if j.get("teletravail") else ""),
            f"<b>{t['contrat']}</b> : {CONTRATS[j['langue']].get(j['contrat'], j['contrat'])}"]
    if salaire_affiche(j):
        meta.append(f"<b>{t['salaire']}</b> : {salaire_affiche(j)}")
    if j.get("date_fin"):
        meta.append(f"<b>{t['jusqu']}</b> : {j['date_fin']}")
    meta.append(f"<b>{t['ref']}</b> : {j['ref']}")
    body = (f"<p class='meta'><a href='{BASE}/'>← {t['toutes']}</a></p>"
            f"<h1>{html.escape(j['titre'])}</h1><p class='meta'>{html.escape(employer(j))}</p>"
            f"<p class='meta'>{'<br>'.join(meta)}</p>{description_html(j)}"
            f"<a class='btn' href='{postuler(j)}'>{t['postuler']}</a>"
            f"<p class='note'>{t['aide']}<br><a href='{mailto(j)}'>{CFG['email_candidatures']}</a></p>")
    head = (f'<link rel="canonical" href="{url(j)}">'
            f'<script type="application/ld+json">\n{jsonld(j)}\n</script>')
    return page(f"{j['titre']} – {lieu(j)}", body, j["langue"], head, j["resume"])


def index_page(jobs):
    cards = "".join(
        f"<a class='card' href='offres/{j['ref']}.html'><strong>{html.escape(j['titre'])}</strong>"
        f"<br><span class='meta'>{html.escape(lieu(j))} · {CONTRATS[j['langue']].get(j['contrat'], '')}</span></a>"
        for j in jobs) or "<p>Aucune offre ouverte pour le moment.</p>"
    pays = " · ".join(PAYS.get(p, p) for p in CFG.get("pays_actifs", PAYS))
    body = (f"<h1>Offres d'emploi</h1><p class='meta'>{pays} — "
            f"{len(jobs)} offre(s) ouverte(s)</p>{cards}"
            f"<p class='note'>Candidatures par e-mail : {CFG['email_candidatures']}</p>")
    return page(f"Offres d'emploi {pays} – {CFG['nom']}", body, "fr", desc=f"Offres d'emploi {pays} – {CFG['nom']}")


def plain(j):
    """Description en texte simple pour les flux."""
    t = TXT[j["langue"]]
    parts = [j["resume"]]
    for key in ("missions", "profil", "avantages"):
        if j.get(key):
            parts.append(t[key] + " : " + " ; ".join(j[key]))
    return "\n\n".join(parts)


def cdata(s):
    return "<![CDATA[" + str(s).replace("]]>", "]]]]><![CDATA[>") + "]]>"


def talent_feed(jobs):
    items = []
    for j in jobs:
        items.append(
            "<job>"
            f"<referencenumber>{cdata(j['ref'])}</referencenumber><title>{cdata(j['titre'])}</title>"
            f"<company>{cdata(recruteur())}</company><city>{cdata(j.get('ville', ''))}</city>"
            f"<state>{cdata(j.get('region', ''))}</state><country>{cdata(j['pays'])}</country>"
            f"<dateposted>{cdata(j['date_publication'])}</dateposted><url>{cdata(url(j))}</url>"
            f"<description>{cdata(description_html(j))}</description>"
            f"<salary>{cdata(salaire(j))}</salary><jobtype>{cdata(j['contrat'])}</jobtype>"
            f"<expirationdate>{cdata(j.get('date_fin', ''))}</expirationdate>"
            "</job>")
    return ('<?xml version="1.0" encoding="utf-8"?>\n<source>'
            f"<publisher>{escape(CFG['nom'])}</publisher><publisherurl>{escape(BASE)}</publisherurl>"
            + "".join(items) + "</source>\n")


def jooble_feed(jobs):
    items = []
    for j in jobs:
        items.append(
            f'<job id="{escape(j["ref"])}">'
            f"<link>{cdata(url(j))}</link><name>{cdata(j['titre'])}</name>"
            f"<region>{cdata(lieu(j))}</region><salary>{cdata(salaire(j))}</salary>"
            f"<description>{cdata(description_html(j))}</description><company>{cdata(recruteur())}</company>"
            f"<pubdate>{cdata(j['date_publication'])}</pubdate><updated>{cdata(date.today().isoformat())}</updated>"
            f"<expire>{cdata(j.get('date_fin', ''))}</expire><jobtype>{cdata(j['contrat'])}</jobtype>"
            "</job>")
    return '<?xml version="1.0" encoding="utf-8"?>\n<jobs>' + "".join(items) + "</jobs>\n"


def generic_feed(jobs):
    items = []
    for j in jobs:
        items.append(
            "<job>"
            f"<id>{cdata(j['ref'])}</id><title>{cdata(j['titre'])}</title><company>{cdata(recruteur())}</company>"
            f"<url>{cdata(url(j))}</url><city>{cdata(j.get('ville', ''))}</city><region>{cdata(j.get('region', ''))}</region>"
            f"<country>{cdata(j['pays'])}</country><date>{cdata(j['date_publication'])}</date>"
            f"<expires>{cdata(j.get('date_fin', ''))}</expires><type>{cdata(j['contrat'])}</type>"
            f"<salary>{cdata(salaire(j))}</salary><remote>{cdata(j.get('teletravail', ''))}</remote>"
            f"<language>{cdata(j['langue'])}</language><description>{cdata(plain(j))}</description>"
            "</job>")
    return '<?xml version="1.0" encoding="utf-8"?>\n<jobs>' + "".join(items) + "</jobs>\n"


def kit(j):
    """Textes prêts à coller pour les sites sans API (fichier hors du site public)."""
    t = TXT[j["langue"]]
    lien = url(j)
    mail = CFG["email_candidatures"]
    sal = salaire_affiche(j) or "Selon profil"
    contrat = j.get("type_contrat_local") or CONTRATS[j["langue"]].get(j["contrat"], j["contrat"])
    def puces(key):
        return "\n".join(f"- {x}" for x in j.get(key, []))
    desc = (f"{j['resume']}\n\n{t['missions']} :\n{puces('missions')}\n\n{t['profil']} :\n{puces('profil')}"
            + (f"\n\n{t['avantages']} :\n{puces('avantages')}" if j.get("avantages") else "")
            + f"\n\nPour postuler : envoyez votre CV à {mail} avec la référence {j['ref']} en objet.\nDétails : {lien}")
    tags = " ".join("#" + w for w in ["emploi", "recrutement", "Maroc", j.get("ville", "").replace(" ", "")] if w)
    champs = (f"Titre : {j['titre']}\nVille : {j.get('ville', '')}\nContrat : {contrat}\nSalaire : {sal}\n"
              + (f"Expérience : {j['experience']}\n" if j.get("experience") else "")
              + (f"Formation : {j['formation']}\n" if j.get("formation") else "")
              + f"E-mail de contact : {mail}\nDate limite : {j.get('date_fin', '')}")
    out = [f"# Kit de publication — {j['ref']} · {j['titre']}", "",
           f"Lien de l'offre : {lien}", "",
           "## Jobsquare.ma / Wzayef / Dreamjob.ma / ANAPEC (formulaire recruteur)", "",
           "Champs à remplir :", "```", champs, "```", "", "Description :", "```", desc, "```", "",
           "## Avito (catégorie Emploi et services > Offres d'emploi)", "",
           "Titre de l'annonce (court) :", "```", f"{j['titre']} – {j.get('ville', '')} – {contrat}", "```", "",
           "Texte :", "```", desc, "```", "",
           "## LinkedIn (post sur la page New Start et sur ton profil)", "", "```",
           f"🔎 Nous recrutons : {j['titre']} à {j.get('ville', '')} ({contrat})\n\n{j['resume']}\n\n"
           f"Le profil :\n{puces('profil')}\n\n💰 {sal}\n📩 CV à {mail} — réf. {j['ref']}\n👉 {lien}\n\n{tags}",
           "```", "",
           "## Facebook (groupes emploi Maroc)", "", "```",
           f"📢 OFFRE D'EMPLOI – {j['titre']} – {j.get('ville', '')}\n\n{contrat} · {sal}\n\n{t['missions']} :\n{puces('missions')}\n\n"
           f"{t['profil']} :\n{puces('profil')}\n\n📩 Envoyez votre CV à {mail} (objet : {j['ref']})\n👉 {lien}",
           "```", "",
           "## WhatsApp (groupes et statut)", "", "```",
           f"*On recrute* : {j['titre']} à {j.get('ville', '')} ({contrat}, {sal}).\nCV à {mail} – réf. {j['ref']}\nDétails : {lien}",
           "```", ""]
    return "\n".join(out)


def sitemap(jobs):
    urls = [
        f"<url><loc>{escape(url(j))}</loc><lastmod>{j['date_publication']}</lastmod></url>" for j in jobs]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(urls) + "</urlset>\n")


VITRINE = "https://www.newstartcareer.com"


def redirection(cible, lang="fr", cible_en=None):
    """Page de renvoi (jobs. est une coulisse depuis le 05/12 : la vitrine est www.newstartcareer.com).
    Pas de JobPosting ici, pour éviter les doublons dans Google for Jobs : le nouveau site les porte."""
    js = (f"var c={json.dumps(cible)};" + (f"if(!/^fr/i.test(navigator.language||'')){{c={json.dumps(cible_en)}}}" if cible_en else "")
          + "location.replace(c);")
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="robots" content="noindex">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(CFG["recruteur"])}</title>'
            f'<link rel="canonical" href="{html.escape(cible)}"><meta http-equiv="refresh" content="0; url={html.escape(cible)}">'
            f'<script>{js}</script></head><body style="font-family:Arial,sans-serif;padding:24px">'
            f'<p><a href="{html.escape(cible)}">Voir nos offres sur newstartcareer.com</a>'
            + (f' · <a href="{html.escape(cible_en)}">See our jobs</a>' if cible_en else "") + "</p></body></html>\n")


def main():
    tous = load_jobs()
    # Offres de l'appli (NS-0XX, champ « besoin ») : leur vraie page est sur www.newstartcareer.com, ici un simple renvoi.
    appli = [j for j in tous if j.get("besoin")]
    jobs = [j for j in tous if not j.get("besoin")]
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "offres").mkdir(parents=True)
    (OUT / "feeds").mkdir()
    (OUT / "index.html").write_text(redirection(VITRINE + "/fr/careers/", "fr", VITRINE + "/en/careers/"), encoding="utf-8")
    for j in jobs:
        (OUT / "offres" / f"{j['ref']}.html").write_text(job_page(j), encoding="utf-8")
    for j in appli:
        (OUT / "offres" / f"{j['ref']}.html").write_text(
            redirection(f"{VITRINE}/{j['langue']}/careers/{j['ref'].lower()}/", j["langue"]), encoding="utf-8")
    (OUT / "feeds" / "talent.xml").write_text(talent_feed(jobs), encoding="utf-8")
    (OUT / "feeds" / "jooble.xml").write_text(jooble_feed(jobs), encoding="utf-8")
    (OUT / "feeds" / "jobs.xml").write_text(generic_feed(jobs), encoding="utf-8")
    (OUT / "sitemap.xml").write_text(sitemap(jobs), encoding="utf-8")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}/sitemap.xml\n", encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    shutil.copy(ROOT / "assets" / "logo.jpg", OUT / "logo.jpg")
    if CFG.get("domaine"):
        (OUT / "CNAME").write_text(CFG["domaine"] + "\n", encoding="utf-8")
    kits = ROOT / "kits"
    kits.mkdir(exist_ok=True)
    for j in jobs:
        (kits / f"{j['ref']}.md").write_text(kit(j), encoding="utf-8")
    # Liens courts et stables vers le formulaire de candidature : /postuler (FR) et /apply (EN).
    # Si le formulaire change d'adresse un jour, on ne change que config.json, jamais les liens déjà publiés.
    if CFG.get("formulaire"):
        for chemin, lg, txt in (("postuler", "fr", "Ouverture du formulaire de candidature…"), ("apply", "en", "Opening the application form…")):
            cible = CFG["formulaire"].rstrip("/") + "/" + lg
            (OUT / chemin).mkdir()
            (OUT / chemin / "index.html").write_text(
                f'<!doctype html><html lang="{lg}"><head><meta charset="utf-8"><meta name="robots" content="noindex">'
                f'<meta http-equiv="refresh" content="0; url={escape(cible)}"><link rel="canonical" href="{escape(cible)}">'
                f'<title>NewStart</title></head><body><p><a href="{escape(cible)}">{txt}</a></p>'
                f'<script>location.replace({json.dumps(cible)}+location.search)</script></body></html>\n', encoding="utf-8")
        # Liens personnels des relances : /p/#<id>-<clé> (espace du candidat) et /stop/#<id>-<clé> (désinscription).
        # La clé reste après le # : elle n'est jamais envoyée à ce site, seulement au formulaire.
        base = CFG["formulaire"].rstrip("/")
        for chemin, cible in (("p", "/p/"), ("stop", "/desinscription/")):
            (OUT / chemin).mkdir()
            (OUT / chemin / "index.html").write_text(
                '<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="robots" content="noindex">'
                '<meta name="referrer" content="no-referrer"><meta name="viewport" content="width=device-width,initial-scale=1">'
                '<title>NewStart</title></head><body style="font-family:Arial,sans-serif;padding:24px">'
                '<p id="m">Ouverture de votre espace NewStart… / Opening your NewStart profile…</p><script>'
                f'var k=(location.hash||"").slice(1);if(/^[0-9]{{1,7}}-[A-Za-z0-9_-]{{10,64}}$/.test(k)){{location.replace({json.dumps(base + cible)}+k)}}'
                'else{document.getElementById("m").textContent="Lien incomplet : copiez le lien entier depuis le mail. / Incomplete link: copy the full link from the email."}'
                '</script></body></html>\n', encoding="utf-8")
    # Lien court WhatsApp : /whatsapp ouvre la conversation avec le bot, message déjà écrit (il doit garder « souhaite postuler »).
    if CFG.get("whatsapp"):
        cible = CFG["whatsapp"]
        (OUT / "whatsapp").mkdir()
        (OUT / "whatsapp" / "index.html").write_text(
            f'<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="robots" content="noindex">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta http-equiv="refresh" content="0; url={escape(cible)}"><title>NewStart</title></head>'
            f'<body style="font-family:Arial,sans-serif;padding:24px"><p><a href="{escape(cible)}">Ouvrir WhatsApp / Open WhatsApp</a></p>'
            f'<script>location.replace({json.dumps(cible)})</script></body></html>\n', encoding="utf-8")
    if CFG.get("google_verification"):
        name = CFG["google_verification"]
        (OUT / name).write_text(f"google-site-verification: {name}", encoding="utf-8")
    print(f"{len(jobs)} offre(s) publiée(s) dans {OUT}")


if __name__ == "__main__":
    main()
