"""Eligibility, not an inferred product claim, for a scoped native result."""

_NATIVE=frozenset((
    'svg','canvas','list','native-field','inventory','markup-preview',
    'ink-canvas','native-board','native-timer','native-raster',
    'native-quiz','native-calendar','native-numeric-panel','native-dated-record','native-persisted-record','native-svg-series','native-workspace-article',
    'native-pixel-grid','native-interval-chart','native-palette','native-empty-palette','native-fragment-palette','native-gradient-position','native-markdown-heading-preview','native-local-task-card','native-fixed-lane-task','native-local-categorized-note','native-live-numeric','native-live-text','native-text-metrics','native-data-reduction','native-box-shadow','native-collection-filter','native-merge-grid','native-table-sort','native-table-import','native-rebuilt-table-import','native-rebuilt-table-filter','native-paired-table-compare','native-saved-document','native-note-collection','native-body-only-note','native-note-sidebar','native-typing-completion','native-document-title-preview','native-rich-heading-preview','native-local-keypad','native-calculation-history',
))

def bound(surface):
    if not isinstance(surface,dict) or surface.get('kind') not in _NATIVE:return False
    key=surface.get('key')
    proof=surface.get('afterSig')
    return (isinstance(key,str) and 0<len(key)<=200 and isinstance(proof,str) and
            0<len(proof)<=200 and not any(ord(x)<32 for x in key+proof))
