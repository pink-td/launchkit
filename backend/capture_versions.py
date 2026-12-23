"""Known recording recipes. Historic evidence is never confused with a new first pass."""
from backend import evidence_reel as E
from backend.core import ROOT,DATA
FROZEN={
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
def recognized(gate,narrative):
    if gate==E.sha(E.secure(ROOT,'tools','offline_trial.py')) and narrative==E.sha(E.secure(ROOT,'tools','narrative_capture.py')):return 'current'
    for tag,(finger,g,n,z) in FROZEN.items():
        if (gate,narrative)!=(g,n):continue
        manifest=E.read(E.secure(DATA,'acceptance','freeze-'+tag+'.json'))
        if manifest.get('fingerprint')!=finger or E.sha(E.secure(DATA,'acceptance',tag+'-frozen-source.zip'))!=z:return None
        inventory=manifest.get('inventory',{}).get('sources',{})
        if inventory.get('tools/offline_trial.py')==g and inventory.get('tools/narrative_capture.py')==n:return tag
    return None
