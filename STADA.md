# Staða – celeb.is og djammari.is (22.12.2026)

Svara notanda á íslensku, stutt. Notandi: markusm (GitHub: markusmt). Notaðu `GH_HOST=github.com gh ...`.

## Verkefni
- `/Users/markusm/projects/personal/celeb-is` → repo `markusmt/celeb-is` (celeb.is, kaldhæðnar furðufréttir, Gemini).
- `/Users/markusm/projects/personal/djammari-is` → repo `markusmt/djammari-is` (djammari.is, viðburðir). Þessi skrá er hér.
- Bæði: GitHub Actions cron (á 6 klst.) sækir efni → Gemini → static HTML → GitHub Pages. Secret `GEMINI_API_KEY` í báðum repoum.
- Botinn pushar `data/` á main: alltaf `git pull --rebase -X theirs` áður en pushað er.

## DNS (HostGator cPanel, ekki ISNIC)
- Bæði lén benda á GitHub Pages (4 A-færslur + www CNAME → markusmt.github.io). Staðfest með dig 22.12.
- **EFTIR:** kveikja á HTTPS þegar vottorð er tilbúið (var "certificate does not exist yet"):
  `GH_HOST=github.com gh api -X PUT repos/markusmt/celeb-is/pages -F https_enforced=true` og sama fyrir `djammari-is`.
  Ef það bilar áfram: fjarlægja og setja aftur cname í Pages stillingum.

## celeb.is (gert)
- Kaldhæðinn texti 4–6 setningar, myndir (hotlink), módel-fallback, nýtt footer/undirtitill.
- Nýtt: grín að klúðri stjórnmálamanna (regla í PROMPT, Guardian Politics feed). Keyrsla ræst, niðurstaða ekki skoðuð.
- Workflow lagað (pull --rebase fyrir push).

## djammari.is (gert)
- `run.py`: SOURCES, Gemini-útdráttur í bútum (CHUNK=900), `data/events.json`, `pick_featured()` (les `data/featured.json`, vantar ennþá), svæðasía (REGIONS/region(), hnappar efst, JS), sía `NOT_FUN` sem hendir fundum/nefndum.
- Heimildir sem skila: Tix, Harpa, Menningarfélag Akureyrar, Reykjavíkurborg, Borgarleikhús, Þjóðleikhús (1), Markaðsstofur Norðurlands/Suðurlands/Reykjaness, Hafnarborg.
- Nýbætt (keyrsla í gangi þegar skráin var skrifuð, árangur óþekktur): Fjarðabyggð, Fljótsdalshérað, Akranes, Stykkishólmur, Grundarfjörður, Snæfellsbær, Ísafjarðarbær, Dalvíkurbyggð.
- Síðasta þekkta staða: 167 viðburðir (Höfuðborgarsv. 107, Norðurland 39, Suðurland 14, Suðurnes 7). Austurland/Vesturland/Vestfirðir tóm áður en bæjarfélög bættust við.
- Markaðsstofur Austur- og Vesturlands skila engu (JS-síður eða fátt á veturna).
- Vestmannaeyjar: barir auglýsa á Facebook/Instagram, ekki hægt að sækja sjálfkrafa.

## Næstu skref
1. Athuga keyrslu: `gh run list -R markusmt/djammari-is -L3`; `git pull --rebase -X theirs`; telja viðburði per heimild/landshluta í `data/events.json`. Laga heimildir sem skila engu.
2. Kveikja á HTTPS fyrir bæði lén.
3. Skoða celeb.is niðurstöður (pólitíkusagrín, myndir).
4. Seinna: `data/featured.json` fyrir viðburð vikunnar, Google Form fyrir skipuleggjendur, PayPal/styrktir viðburðir ("Kynning"-merking), auglýsingar (AdSense + persónuverndartilkynning), bíó/keilur/afþreying, README.
5. Ráðleggja notanda: eyða gamla Gemini-lyklinum / skipta um lykil (nýi var límdur í spjall); segja upp Smash Balloon Instagram Feed Pro áskrift gamla WordPress djammari.is.

## Tæknileg atriði
- Gemini 503 oft; beiðnir >~2k stafir bila. Módel: gemini-3.1-flash-lite → gemini-flash-lite-latest → gemini-flash-latest.
- Python 3.9 lókal, 3.12 í Actions.
- Computer Use (Chrome gluggi, cPanel Zone Editor) þarf aðeins ef DNS breytist meira; gamla cpsess slóðin gæti runnið út.
