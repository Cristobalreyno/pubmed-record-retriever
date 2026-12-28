"""Retrieve PubMed citations by PMID with a resumable SQLite cache."""
import argparse
import csv
import hashlib
import os
import re
import sqlite3
import sys
import time
import xml.etree.ElementTree as ET
from contextlib import closing
from http.client import HTTPException
from urllib.parse import urlencode
from urllib.request import urlopen

ENDPOINT = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
DEMO = b"""<PubmedArticleSet><PubmedArticle><MedlineCitation>
<PMID>1</PMID><Article><ArticleTitle>Synthetic <i>example</i> citation</ArticleTitle>
</Article></MedlineCitation></PubmedArticle></PubmedArticleSet>"""


def parse(raw, requested):
    root = ET.fromstring(raw)
    if root.tag != "PubmedArticleSet" or root.find(".//ERROR") is not None:
        return "unexpected_response", ""
    records = root.findall("PubmedArticle") + root.findall("PubmedBookArticle")
    if not records:
        return "empty_response", ""
    if len(records) != 1:
        return "multiple_records", ""
    article = records[0]
    citation = article.find("MedlineCitation")
    if citation is None:
        citation = article.find("BookDocument")
    if citation is None or (citation.findtext("PMID") or "").strip() != requested:
        return "id_mismatch", ""
    title = citation.find("Article/ArticleTitle")
    if title is None:
        title = citation.find("ArticleTitle")
    text = " ".join("".join(title.itertext()).split()) if title is not None else ""
    return ("ok", text) if text else ("missing_title", "")


def fetch(pmid):
    params = urlencode(dict(db="pubmed", id=pmid, retmode="xml",
                            tool="pubmed_record_retriever", email=os.environ["NCBI_EMAIL"]))
    time.sleep(0.4)
    with urlopen(ENDPOINT + "?" + params, timeout=30) as response:
        return response.read()


def retrieve(ids, db, request):
    db.execute("""CREATE TABLE IF NOT EXISTS citations(
        pmid TEXT PRIMARY KEY, xml BLOB NOT NULL, sha256 TEXT NOT NULL,
        retrieved_utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    for pmid in dict.fromkeys(ids):
        if not re.fullmatch(r"[1-9][0-9]*", pmid):
            raise ValueError("invalid PMID")
        saved = db.execute("SELECT xml,sha256 FROM citations WHERE pmid=?", (pmid,)).fetchone()
        if saved:
            raw, digest = saved
            if hashlib.sha256(raw).hexdigest() != digest:
                yield pmid, "cache_corrupt", "", "cache"
                continue
        else:
            try:
                raw = request(pmid)
            except (OSError, HTTPException):
                yield pmid, "network_error", "", "request"
                continue
        try:
            status, title = parse(raw, pmid)
        except (ET.ParseError, LookupError, ValueError):
            status, title = "invalid_xml", ""
        if status == "ok" and not saved:
            with db:
                db.execute("INSERT INTO citations(pmid,xml,sha256) VALUES (?,?,?)",
                           (pmid, raw, hashlib.sha256(raw).hexdigest()))
        yield pmid, status, title, "cache" if saved else "request"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--cache", help="SQLite file for live requests")
    parser.add_argument("pmids", nargs="*")
    args = parser.parse_args()
    if args.demo:
        if args.pmids or args.cache:
            parser.error("use --demo alone")
        ids, cache, request = ["1"], ":memory:", lambda _: DEMO
    else:
        if not args.cache or not args.pmids or not all(
                re.fullmatch(r"[1-9][0-9]*", x) for x in args.pmids):
            parser.error("supply --cache FILE and positive numeric PMIDs")
        if not os.getenv("NCBI_EMAIL"):
            parser.error("set NCBI_EMAIL for live requests")
        ids, cache, request = args.pmids, args.cache, fetch
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(["pmid", "status", "title", "source"])
    failed = False
    try:
        with closing(sqlite3.connect(cache)) as db:
            for row in retrieve(ids, db, request):
                writer.writerow(row)
                failed |= row[1] != "ok"
    except sqlite3.Error as error:
        parser.error(str(error))
    return 3 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
