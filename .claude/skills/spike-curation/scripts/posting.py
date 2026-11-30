"""Decisions posted to the curation app on port 8796 as the page posts them."""
import json
import urllib.request


def post(sort, curation, event, version):
    """One decision of the agents; the new table."""
    body = json.dumps({**event, 'sort': sort, 'curation': curation, 'version': version, 'user': 'claude'}).encode()
    return json.load(urllib.request.urlopen(urllib.request.Request('http://localhost:8796/', data=body, method='POST'), timeout=3600))
