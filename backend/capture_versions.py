"""Known recording recipes. Historic evidence is never confused with a new first pass."""
import re

from backend import evidence_reel as E
from backend.core import ROOT,DATA
FROZEN={
 'nt25':('39220cf1f16ba2222a7e790d97a5c590ba1842c5aca82adfec8e190d831bc537','8e0d934d6fa17e10aee6c248508331f2680f51be0ac3c0893106bd54a269a292','0719a7279deda0a145a1802e4545faca8eabec8ad74b5ae2b5a420c38603fd31','af66be4619d8d8bfc77c011b78290a2d229b6f03161ed0be5175f9652005440c'),
 'nt18':('049bc2b04a1983e13519e94cc30b67745882e1549275ed2c19f974cdae8900c6','05ab415f9fb34d769b0904c7ee62958869ada0a66ad4e184b5c9a0a29d5cf3c5','02f838194ae850f12d61844d6b9300a3b10089631aaf2025b41059c8b828f64c','035d4feb0361c2878ebb84d359c512345cfa1904fbb93730b0b15c06027f247e'),
 'nt16':('a1336cdecbdaa88a8a200469200f2873f0410b99a03ea61d2d5e9e1185390ecb','61b278202c4bce68c194cc4c6661eb53e8c6683bfbd6b748b7348b6c8aa054f7','66a5875382117ddd92f6befc38fb29e28bc36ef81d342b343eda770e6afd73fd','517367f9f99d0396720f6aba795048f7a43dbafe0f0e3275a058fdffff9fa192'),
 'nt15':('42a983bacf1cc009c8cad029f94bc48e927a41cf792f796d4b1b5cb1e2e7a489','727af9b8ab682be689423e2dae9a6db8d11aafe4f2ac5174f028dbcca1c9ee76','595ed9c8635ad8ea8034e43dbcaa38c99a54942e1986f3eb532f1b16c48dc1a4','4b19ffafcd25d17f9ce6cb20a6e78fac81fa830a040b4d0ef5b3e983f3358343'),
 'nt14':('a5c812ad0ce8008619f7b9033e94993c393dca73adeec4f4070c7f28e6888767','3a16669297ce021bb42456d3e7f8c22944739643d69c6fe7ebbe0abf7f9953f3','8463cde1c4d9f5be6cf31e625d456d03ef52854c88cfc4bb836b61c376dcb29d','67d581df17aceb374a9b925160e52ee820865a227852ef85a9a7915e217b216b'),
 'nt13':('0e09629360e632d080dc745d8c98af5b78d3fdfa067076d272904e8cbdf7758a','873986f2c718db91455c59b70f774240e807277f69cc5b8078d1d6a5b97d5e6b','c764353eac1a463595279757e263d45f9935db23240c6126742b00497fb0a30d','f53b5d7273a6a54c9539b98403f060eed5fe0411985fee413875ca9496e091a7'),
 'nt12':('92917af56b5960d6e8aad6e92fdf30f4b578a4213fb8296d5f8b80a1901295aa','73e5392bfc16d575993a62ad77ade65783b41e182f5921569ccdfa8c78ebfdad','c50409d20f41ce3b17094412fa182b6639005e74f4b781591ca483b306a7cb70','5e6ce9b5d09f4a329b9b7c36e85ab25968a3960740c7669c7935b3fb6937677a'),
 'nt11':('0b2d00960c4fbe5bc555c7fdcf97bf1c8cf10809c69e55749b530eb05ba1b897','3b1e42f6ef2d9e8a9080b77438b7e1be2520b7f510fd2ac3cd23d353f50cf4c5','89586f75c133130ffe3ad069f81cdb6779fc4759373f6042201b6cd7891b9ff7','be9cd89b19fea85ba815650d3bd71bc82add8d6d006ca5e8ad1baa4c6fa66085'),
 'nt10':('526598ea8f91d12f2330bfd38d498f6ac207dbe3870398e93a7fff0d620b443e','d932fd4855670c3f603b9e4d830294c1a496326c94471f3473f2b477381f3978','98de08e007d27c71b87f8b86a5f9e9992e3d02629b5e4dc0f8107050e548009d','f16f1e15b0c8d0510e0934e479c6382ae98a970163aac4fc914c53e05ba13f9e'),
 'nt9':('f12a7cd0fc8bbcf3afab0ef809a47533986a898fed036275eef366b8bea50471','3bedf2689c9d60befca4b01983ea5ea2576f0c259f9cc8addb74c9a5da1a596d','59528fee174018361cc8b010c825c0e66575da49a64eafea138b06c4ec9774df','ad99c98f363956f2e7499422c9ee089652739b4c3c6bd6d5476891a526a85a3d'),
 'nt7':('159dbe8336695ff1662741e6ee4408d318622182e050734bb25704ec8509badd','7e85608b2b31f6070e8d592aeae0178b43c34db5c03be3e0253d9d3d8c176397','cb4478fae4728bd1f117ac1697eeaf37b2035b11dae5b272483035aa0e512b74','5343ce2cde851464fc1d5f30ce335d7b541bb2a6b75f60b9eeffb80df782909e'),
 'nt6':('eb06ae3d1d8a3dd77a1c142bd81731adbba058f4460a9643f7004bf30cf1e53d','bb08cd54c5f40bb159964ea5908fc8356df5e2a4bc876ffedd825cafb648f83e','99c9e82f3b689c5613efa109ec5e353a648dd8ecf361c5f2f26e34caddaabb91','1b32f2cd717a52b9128d4dddffaa0bbbee4ec4b03af475bd9865c240c6aaf7df'),
 'nt5':('3a931415f53dc9ed0cad47fe4867ce0dfe58df43978b6a096dbbb32294772324','99dd321c2925e34a2cbd8456e9a993e431cabd4e4c4a1579a8d55f79bdf3e33e','e0b5a426767dd9d65d09d7e9551c339c7f739678e7eeabd4db174187abee91f1','d98a21aae8ae8c4cf1e11162e8e3bd75b591400e13c415b688b69621d5403f46'),
 'nt4':('f386059d238cc0e70b8bf3aace4009f451e4c09923b2c6821ff1c6a9f9662e71','d6056aa71cb26fdefd123bacbea28b09fcfb34c8c4d2403ef43d31cb38aeac3a','05f88c3b9477ea3e299c35052a8e3df79c110638ffc4d9552ca819ce5651752e','e9914c2bebfd9446df56a33e61dc4896fae472151a05b0c369ce9e6fe738295b'),
 'stock-recut-dev':('66093313d2b13dec7eaa548aa5f8619fdcc884821f4de8fe224aebb27bc1a8a1','71df0567448dfa8ce5b44b1d67a1ea49eda9a4556556433039853a917a7654eb','b6cba9df8c39a01de035ec05db04266b030b3ffd5b0a76c42393898c96c7e80c','8ebbd01be76ee9422bf55e1c384e2e7a985e4669f8068a2cac1e6c31c83c2fd1'),
 'nt3':('7cc13ca8f4157799d2d73325c3a6ec14886d6aec6fa625634654b571acdc37ff', 'cb2fe5f2ed97722ffd11631499069de420c37b0177b65945270061076c0379d0', 'f6befe13e1caae1dcbc22540beabfc79005729112ba61d3035cbd8db44d52877', '959890442280d5b9e0a37d4d327ca7f759a68fd92f54b4c44d058a782226d56e'),
 'nt1':('d4955468b9a11fa3ac8e2f153cc2a524105dc845edc9de4ba9b0a2eb3de2ab3d', '5952651b24f0fa65e008cbc03e3cc3a099c494da63b429e4f1a1ae213cf4b695', '2b00cac12ef0c9c5f223a351fb851a84a4bf0db7b600a25e2633aeeb9af1a862', '5ec53ecf30c471a38f24083cdad56fbca0f553f742d55298317cf1d96ae2acfb'),
 'af8':('fa226a2d6df4324fc940d4614db70f358391ee0cda36b031dc131ce2eedf0300', '965ec1bd9e37525b38be75c2b214f2cf5f0a9e14097a83ba7803a72bbfb84606', '95dee1583b6983b45e76e56621edea91b034207b39215c3407576912acc8cfde', '96c192e2e07a258e302d68b3cba2fe17d18b4d29c3a1d1ebbd6f875523e09506'),
 'af6':('84bc88b9e0894a659e1a02846601449e046d57f24318cef55fe34aae5278a558', 'd377063ebdfaa058a945918f48cd68725187571f648681150f23c49519ab57e5', 'c89164fdae07f00391298efd59010d094c650eae9e067fbca6e3d5f12918d5cb', 'cfae34c0f803a57f81079ecda9c749bfbbd494de3050c53bea8ebd72e9546293'),
 'af5':('d6931526e4eb5f02217087b7e756ae7a711a95023b58c4996c712c20af28e086', 'ef19b3e7ede9668ad9239e705f3c7783a7ab086a67121fd6b0d6821d3e8fe057', 'c79c4c25853008c7811ba8956bd52244e384add94f4d87f71f1c7aee4a0361cc', '5f80727e8b8fb2a75e4193c770ab2654fbc5d3fe706663eb0c6a1e09309d434b'),
 'paired-route-dev':('ef24fbb5aaea9c6913e7983dcf413f3f740eafad8a2aac027dcdfbff2ec6cb65', '11180266ec3c1ca7946b25dc0d0b5c1e158d43edffdc2f9410861428e60ecb69', '8d22b9fa4d97d227f15ac2367414dde9ee4be8fe53ec94198d67ef3d716302b1', '74ad82eda08738b3d0cf46f4819b647d0ddd792e648abc2b56b568a8f06fd6e1'),
 'af4':('e17dc4409a42fd9cd3a5ade0efa39e5a4a4ef8371b5cabea7bd17587ece991e4', '105dc1ca27eeb308e05567ad084902d08d51e659c8c599fa35b29bcc79eed527', 'b4036dc2a37a49a7009e7962442ca79d694147e40e5e1a6972f2b61fdb967e78', '212dfc5cb12d24ea77ff4f4b73141a7141ac90cf20be7d997353901be3129e6e'),
 'af3':('e9e66acc25a21673629f7424a1f343bfe78694ff045a92260c6848123df86cd5', '295369dd343688777845cd1a2e712ac783865df9bfbe482670e5f8466f2d78ac', 'e9ee90a1647bd33a743df6faaa6070353f1e703f055f8a39095f21852371175a', 'a7e1fae998d4ccbb2fa1c1c4632de0e9ccba211105aab13f3c55025ded215a70'),
 'af1':('969d9b8f844c595f4e8452beea57e8275c1ee514f362b127ef6803bc25b71d8e','34b9d7a35e10b426821cc5bb7cf618e897c0de60c1d04625150737d5e6fa1a82','5fb0dc35ebb531a5b50bb2cc2aed27c69d5b6afc602a06f542a18df435cfb5dc','8d68eb4c08d727708781342b1a3abb691d53d30de18ed3a1b888b51d9821cb3b'),
 'af2':('8ef060eef593d438b1e96de1779dfc7f10862b0f61c8b7e9b4f0d4ee85ac80f5','de63b7ac79662f1c08574879e63a67b38384d5fc6a8711ace1bc2f7382face67','e4fae8725fca322ce547a96633be36c869f47077db1a8fa5b82635ca8617770c','5cfcf8e75220ddaddeab2281129c8ccb2986f087e8f16fdde24bcfa5c6a628da')}

# Independently checked SHA-256 of the two released source blobs at public
# commit dfb2440b948acded928d66bf0f7700929deed64c. This is a saved-proof reader,
# not permission to start old workers or a wildcard for unregistered versions.
_RELEASED_V2_BEFORE_ENTRY_LINK=(
    "f24da8db13bd938dd006a421cb2653c30261c6b0ece37f77cdfab5d123c7b5c5",
    "a90c02c68651c0d13e9c2e9d40dd750642ce1cac5c1d18900cdae04217918065",
)
# A later, audited v2 milestone with source blobs independently checked at
# public commit 7f295cdb9b827f27147df2947b40804a777ff6a7. The selector is the
# exact pair, regardless of how many surrounding release commits share it.
_RELEASED_V2_ENTRY_LOCKED_DELIVERY=(
    "b01ae43c67c28b52dca76fc8ee671bc64922b850b0c27776241191bd64d08a05",
    "1f2d74a67503ea8e79c428ad6630a17531907899d6c48fe3ebc49e6a7a6bae50",
)
# SHA-256 of both capture workers in audited source commit 9cb950f58484c544bffbcd1d05f01d1ddbc8cb50.
# This pair has the same delivered/negative-control archive contract. No earlier
# or newer worker pair becomes eligible by matching a project name or a recipe alias.
_RELEASED_V2_VERIFIED_SEED_DELIVERY=(
    "6ba5b6abd5b3abf611ec87ff73795c0421d7bcacb5b054a4d76805a92b83eed9",
    "591051b7e850c1888efb688210bccdca39dc292ff7d33913bddbefda705cfc76",
)
DELIVERED_V2="released-v2-entry-locked-delivery"
_HEX64=re.compile(r"[a-f0-9]{64}")
_HEX40=re.compile(r"[a-f0-9]{40}")
_FILM=re.compile(r"[a-f0-9]{16}")
_DID=re.compile(r"(?:diag|offline-fixture)-[a-f0-9]{9,28}")
_REPO=re.compile(r"[A-Za-z0-9_-]{1,60}/[A-Za-z0-9_.-]{1,100}")


def _match(pattern,value):
    return isinstance(value,str) and pattern.fullmatch(value) is not None


def _released_v2(gate,narrative,trial,proof,parent,trial_sha,*,delivered=False):
    # The caller supplies the digest of the actual trial.json, not a value
    # read from that document. Its original archive and artifact file digests
    # are checked independently by the ordinary capture/encoder boundary.
    if not all(isinstance(x,dict) for x in (trial,proof,parent)) or not _match(_HEX64,trial_sha):
        return False
    from tools.preview_contract import CONTRACT,selected
    did,repo,revision,archive=(trial.get(k) for k in ("runId","repo","revision","archiveSha256"))
    if (not _match(_DID,did) or not _match(_REPO,repo) or ".." in repo or
        not _match(_HEX40,revision) or not _match(_HEX64,archive)):
        return False
    if delivered:
        official=f"https://codeload.github.com/{repo}/zip/{revision}"
        clip=proof.get('clip')
        if (parent.get('sourceClass')!='public-github' or parent.get('officialSource')!=official or
            parent.get('status')!='candidate' or parent.get('stage')!='delivery' or parent.get('filmPass') is not True or
            parent.get('archiveName')!=archive+'.zip' or not _match(_FILM,parent.get('nativeCandidate')) or
            parent.get('recoveryMode') or proof.get('selectedEntry') or trial.get('selectedEntry') or
            not isinstance(clip,dict) or not _match(_HEX64,clip.get('sha256'))):
            return False
    elif parent.get('filmPass') is not False:
        return False
    if (trial.get("schema")!="launchkit.offline_trial/v1" or trial.get("status")!="verified" or
        trial.get("offline") is not True or trial.get("previewContract")!=CONTRACT or
        trial.get("runnerSha256")!=gate or trial.get("filmPass") is not False or
        proof.get("schema")!="launchkit.narrative_capture/v1" or proof.get("status")!="verified" or
        proof.get("sameSession") is not True or proof.get("filmPass") is not False or
        proof.get("previewContract")!=CONTRACT or proof.get("trialRunnerSha256")!=gate or
        proof.get("narrativeRunnerSha256")!=narrative or proof.get("trialSha256")!=trial_sha or
        parent.get("schema")!="studio/public-github-diagnosis/v1" or
        parent.get("sourceClass") not in ("public-github","synthetic-local-fixture") or
        parent.get("singleActionVerified") is not True or
        parent.get("runnerSha256")!=gate or parent.get("receiptSha256")!=trial_sha):
        return False
    if any(x.get("id")!=did or x.get("repo")!=repo or x.get("revision")!=revision or
           x.get("archiveSha256")!=archive for x in (parent,proof)):
        return False
    preview=selected(trial,archive,need_action=True)
    if not preview or parent.get("previewHealth")!=preview or proof.get("seedEntry")!=preview["entry"]:
        return False
    winner=trial["chosenEvidence"]
    seed,seed_sha=proof.get("seedTakeIndex"),proof.get("seedTakeSha256")
    if type(seed) is not int or seed not in winner["takeIds"] or not _match(_HEX64,seed_sha):
        return False
    matches=[e for e in trial["evidence"] if e.get("id")==seed]
    return bool(len(matches)==1 and matches[0].get("file")==f"take{seed:02d}.clip" and
                matches[0].get("entry")==preview["entry"] and matches[0].get("sha256")==seed_sha)


def recognized(gate,narrative,*,trial=None,proof=None,parent=None,trial_sha=None):
    if gate==E.sha(E.secure(ROOT,'tools','offline_trial.py')) and narrative==E.sha(E.secure(ROOT,'tools','narrative_capture.py')):return 'current'
    if (gate,narrative)==_RELEASED_V2_BEFORE_ENTRY_LINK:
        if _released_v2(gate,narrative,trial,proof,parent,trial_sha):
            return "released-v2-before-entry-link"
        return None
    if (gate,narrative) in (_RELEASED_V2_ENTRY_LOCKED_DELIVERY,_RELEASED_V2_VERIFIED_SEED_DELIVERY):
        return DELIVERED_V2 if _released_v2(gate,narrative,trial,proof,parent,trial_sha,delivered=True) else None
    for tag,(finger,g,n,z) in FROZEN.items():
        if (gate,narrative)!=(g,n):continue
        manifest=E.read(E.secure(DATA,'acceptance','freeze-'+tag+'.json'))
        if manifest.get('fingerprint')!=finger or E.sha(E.secure(DATA,'acceptance',tag+'-frozen-source.zip'))!=z:return None
        inventory=manifest.get('inventory',{}).get('sources',{})
        if inventory.get('tools/offline_trial.py')==g and inventory.get('tools/narrative_capture.py')==n:return tag
    return None
