# PubMed Record Retriever

Retrieve article titles by PubMed identifier (PMID), validate the primary identifier in the XML response and resume interrupted work from a local SQLite cache.

**Development preview.** This standalone example uses a synthetic citation for the demo and simulated responses for the tests. It ships without research records or search histories.

## Run offline

Python 3.9+ with SQLite support. No third-party packages are needed.

```sh
python3 pubmed.py --demo
python3 -m unittest -v
```

The demo prints a tab-separated row with the title *Synthetic example citation*. It uses an in-memory cache and never contacts NCBI.

## Retrieve public citations

Set NCBI_EMAIL to your contact address. The program sends it to NCBI as an E-utilities contact parameter. Replace the example address before running.

```sh
export NCBI_EMAIL='your-address@example.org'
python3 pubmed.py --cache citations.sqlite 31452104 31452104 30049270 > first.tsv
python3 pubmed.py --cache citations.sqlite 31452104 30049270 > resumed.tsv
```

Each distinct PMID is processed once per invocation. Successful records are committed individually with the original XML, a SHA-256 digest and the retrieval time in UTC. The second run reads verified records from the cache. Use a fresh cache to refresh older citations.

## Interpreting output

| Status | Meaning |
|---|---|
| ok | A single record has the requested primary PMID and a title |
| network_error, invalid_xml, unexpected_response | Retrieval or parsing failed. Retry later |
| empty_response, multiple_records, id_mismatch, missing_title | Inspect the response before drawing conclusions |
| cache_corrupt | The stored digest does not match the XML. Preserve the file and use a new cache |

Output columns are pmid, status, title and source. A failed request is not evidence that a publication is absent. Repeating the command retries uncached records. Exit codes are 0 for success, 2 for usage or database errors and 3 for incomplete results.

Use this tool for small lists in a single process. It waits 0.4 seconds before each live request. For large searches, consult the [NCBI E-utilities documentation](https://www.ncbi.nlm.nih.gov/books/NBK25497/). Keep local databases and exported records outside source control.
