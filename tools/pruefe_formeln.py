#!/usr/bin/env python3
"""Prueft ein UnlockGame-Quiz (JSON) auf Formatfehler und Formelschreibweise.

Aufruf:  python3 -I tools/pruefe_formeln.py quizes/<datei>.json [weitere.json ...]

Rueckgabe: 0 = sauber (Warnungen erlaubt), 1 = Funde, 2 = falscher Aufruf.
Nur Standardbibliothek, keine Netzzugriffe, nichts wird veraendert.

Die Regeln fuer $...$ / $$...$$ und die Befehlsliste entsprechen dem Parser der App
(RichTextParser, MathParser, MathSymbols; Entwurf Ticket #92). Aendert sich die
Teilmenge in der App, muss BEFEHLE hier mitgezogen werden.
"""
import json
import re
import sys

# --- Grenzen (wie MathLimits in der App) ---
MAX_FORMULA_LENGTH = 300
MAX_DEPTH = 6
MAX_FORMULAS_PER_TEXT = 20
# --- Textlaengen (wie die Importgrenzen der App, in UTF-16-Einheiten wie Kotlin String.length) ---
MAX_QUESTION_LENGTH = 1000
MAX_ANSWER_LENGTH = 500
MAX_EXPLANATION_LENGTH = 2000
MAX_CATEGORY_LENGTH = 100

# --- Unterstuetzte Befehle (ohne Backslash) ---
# WICHTIG: Diese Liste ist mit MathSymbols.kt (symbols, functions, bigOps, doubleStruck)
# und den fest verdrahteten Befehlen in MathParser.parseCommand der App synchron zu halten:
# genau die Befehle, die die App kennt, nichts mehr und nichts weniger.
BEFEHLE = frozenset("""
frac dfrac tfrac sqrt sum prod int oint lim max min sup inf overline bar text mathrm mathbb
alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi
pi varpi rho varrho sigma varsigma tau upsilon phi varphi chi psi omega
Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega
sin cos tan exp ln log det arg deg
le leq ge geq neq ne approx equiv sim ll gg to rightarrow leftarrow mapsto
Rightarrow Leftarrow Leftrightarrow implies iff forall exists
in notin subset subseteq supset supseteq cup cap emptyset setminus land lor neg wedge vee
cdot times div pm mp infty partial nabla ldots cdots circ
left right quad qquad
""".split())
# Befehle aus genau einem Nicht-Buchstaben: \, \; \{ \} \| \% \$
SONDERZEICHEN = frozenset(",;{}|%$")
MATHBB_ERLAUBT = frozenset("NZQRC")

STEUERZEICHEN = {
    "\u0008": "U+0008 (Rueckschritt, aus \\b)",
    "\u0009": "U+0009 (Tab, aus \\t)",
    "\u000a": "U+000A (Zeilenumbruch, aus \\n)",
    "\u000c": "U+000C (Seitenvorschub, aus \\f)",
    "\u000d": "U+000D (Wagenruecklauf, aus \\r)",
}

TYPEN = ("SINGLE_CHOICE", "MULTIPLE_CHOICE")
ALTTYPEN = ("FORMULA",)  # wird beim Import zu MULTIPLE_CHOICE


def laenge(text):
    """Laenge in UTF-16-Einheiten, wie String.length in Kotlin."""
    return len(text.encode("utf-16-le")) // 2


def leer(text, idx):
    """Leerraum an Position idx wie RichTextParser.isSpaceAt: Tab und U+000C nie
    (meist kaputte JSON-Escapes wie \\theta), U+000A und U+000D nicht, wenn ein
    ASCII-Buchstabe folgt (\\nu, \\rho)."""
    c = text[idx]
    if c in "\t\u000c":
        return False
    if c in "\n\r":
        return not (idx + 1 < len(text) and ("a" <= text[idx + 1] <= "z" or "A" <= text[idx + 1] <= "Z"))
    return c.isspace()


def display_ende(text, von):
    """Index des schliessenden $$ oder -1; \\x wird uebersprungen (wie findDisplayClose)."""
    j, n = von, len(text)
    while j < n:
        if text[j] == "\\":
            j += 2
            continue
        if text[j] == "$" and j + 1 < n and text[j + 1] == "$":
            return j
        j += 1
    return -1


def formeln_finden(text):
    """Zerlegt wie RichTextParser.split. Gibt (formeln, unpaarig) zurueck.

    formeln: Liste (inhalt, display, roh); unpaarig: Liste von Positionen
    eines $, das eine Formel oeffnen wuerde, aber nie schliesst.
    """
    formeln, unpaarig = [], []
    if "$" not in text:
        return formeln, unpaarig
    n = len(text)
    i = 0
    while i < n:
        c = text[i]
        if c == "\\" and i + 1 < n and text[i + 1] == "$":
            i += 2
            continue
        if c != "$":
            i += 1
            continue
        if text.startswith("$$", i):
            ende = display_ende(text, i + 2)
            if ende != -1 and any(not (ch.isspace() and ch not in "\t\u000c") for ch in text[i + 2:ende]):
                formeln.append((text[i + 2:ende], True, text[i:ende + 2]))
                i = ende + 2
                continue
        j = i + 1
        if j < n and not leer(text, j) and text[j] != "$":
            k = j
            ende = -1
            while k < n:
                if text[k] == "\\" and k + 1 < n:
                    k += 2
                    continue
                if text[k] == "$" and not leer(text, k - 1) \
                        and (k + 1 >= n or not text[k + 1].isdigit()):
                    ende = k
                    break
                k += 1
            if ende != -1:
                formeln.append((text[j:ende], False, text[i:ende + 1]))
                i = ende + 1
                continue
            unpaarig.append(i)
        i += 1
    return formeln, unpaarig


def formel_pruefen(f):
    """Gibt eine Liste von Fund-Texten fuer eine Formel zurueck."""
    funde = []
    kurz = f if len(f) <= 40 else f[:37] + "..."
    kurz = kurz.replace("\n", "\\n")
    if len(f) > MAX_FORMULA_LENGTH:
        funde.append("Formel zu lang (%d > %d Zeichen): %s" % (len(f), MAX_FORMULA_LENGTH, kurz))
    for i, ch in enumerate(f):
        if ch in STEUERZEICHEN:
            if ch == "\u000a" and not (i + 1 < len(f) and "a" <= f[i + 1].lower() <= "z"):
                continue  # Zeilenumbruch ohne Buchstaben danach: kein Backslash-Verdacht
            funde.append("Steuerzeichen %s in Formel, vermutlich fehlt der doppelte Backslash im JSON: %s"
                         % (STEUERZEICHEN[ch], kurz))
            break
    if "&" in f:
        funde.append("'&' ist nicht unterstuetzt: %s" % kurz)
    # Befehle
    i, n = 0, len(f)
    tiefe = maxtiefe = 0
    while i < n:
        c = f[i]
        if c == "\\":
            m = re.compile(r"[A-Za-z]+").match(f, i + 1)
            if m:
                name = m.group(0)
                if name not in BEFEHLE:
                    funde.append("Befehl ausserhalb der Liste: \\%s in %s" % (name, kurz))
                elif name == "mathbb":
                    mm = re.compile(r"\s*\{\s*([^{}]*?)\s*\}").match(f, m.end())
                    if not mm or mm.group(1) not in MATHBB_ERLAUBT:
                        funde.append("\\mathbb nur mit {N}, {Z}, {Q}, {R} oder {C}: %s" % kurz)
                i = m.end()
                continue
            if i + 1 >= n:
                funde.append("Formel endet mit einem einzelnen Backslash: %s" % kurz)
                i += 1
                continue
            nxt = f[i + 1]
            if nxt == "\\":
                funde.append("Zeilenumbruch \\\\ ist nicht unterstuetzt: %s" % kurz)
            elif nxt not in SONDERZEICHEN:
                funde.append("Befehl ausserhalb der Liste: \\%s in %s" % (nxt, kurz))
            i += 2  # \{ und \} zaehlen nicht als Klammer
            continue
        if c == "{":
            tiefe += 1
            maxtiefe = max(maxtiefe, tiefe)
        elif c == "}":
            tiefe -= 1
            if tiefe < 0:
                funde.append("Schliessende } ohne oeffnende: %s" % kurz)
                tiefe = 0
        i += 1
    if tiefe > 0:
        funde.append("%d nicht geschlossene { : %s" % (tiefe, kurz))
    if maxtiefe > MAX_DEPTH:
        funde.append("Verschachtelung zu tief (%d > %d): %s" % (maxtiefe, MAX_DEPTH, kurz))
    return funde


def text_pruefen(text, melde):
    """Prueft einen Text (Frage, Antwort, Erklaerung). melde(Meldung, ist_fund)."""
    for ch, name in STEUERZEICHEN.items():
        if ch == "\u000a":
            continue
        if ch in text and not any(ch in fo[0] for fo in formeln_finden(text)[0]):
            melde("Steuerzeichen %s ausserhalb von Formeln (fehlender doppelter Backslash?)" % name, False)
    formeln, unpaarig = formeln_finden(text)
    for pos in unpaarig:
        ausschnitt = text[pos:pos + 25].replace("\n", "\\n")
        melde("unpaariges $ an Position %d (bleibt in der App Text; woertliches $ als \\$ schreiben): %s"
              % (pos, ausschnitt), True)
    if len(formeln) > MAX_FORMULAS_PER_TEXT:
        melde("%d Formeln im Text, die App zeigt nur die ersten %d als Formel"
              % (len(formeln), MAX_FORMULAS_PER_TEXT), True)
    for inhalt, _display, _roh in formeln:
        for fund in formel_pruefen(inhalt):
            melde(fund, True)


def quiz_pruefen(pfad):
    """Gibt (funde, warnungen) als Listen von Zeilen zurueck."""
    funde, warnungen = [], []
    try:
        with open(pfad, "r", encoding="utf-8") as fh:
            daten = json.load(fh)
    except (OSError, UnicodeDecodeError) as e:
        return ["%s: Datei nicht lesbar: %s" % (pfad, e)], warnungen
    except ValueError as e:
        return ["%s: kein gueltiges JSON: %s" % (pfad, e)], warnungen
    if not isinstance(daten, list):
        return ["%s: oberste Ebene muss eine Liste von Fragen sein" % pfad], warnungen
    if not daten:
        warnungen.append("%s: Liste ist leer" % pfad)

    ids, fragen = {}, {}
    ohne_typ = 0
    for idx, q in enumerate(daten):
        if not isinstance(q, dict):
            funde.append("%s: Eintrag %d ist kein Objekt" % (pfad, idx))
            continue
        qid = q.get("id")
        name = "id=%s" % qid if isinstance(qid, str) and qid else "Eintrag %d" % idx

        def fund(feld, msg, f=funde, nm=name):
            f.append("%s: %s [%s]: %s" % (pfad, nm, feld, msg))

        def warn(feld, msg, nm=name):
            warnungen.append("%s: %s [%s]: WARNUNG %s" % (pfad, nm, feld, msg))

        # Pflichtfelder und Typen
        for feld in ("id", "category", "question"):
            w = q.get(feld)
            if not isinstance(w, str) or not w.strip():
                fund(feld, "Pflichtfeld fehlt oder ist kein nichtleerer Text")
        ans = q.get("answers")
        if not isinstance(ans, list) or not ans:
            fund("answers", "Pflichtfeld fehlt oder ist keine nichtleere Liste")
            ans = []
        elif not all(isinstance(a, str) for a in ans):
            fund("answers", "alle Antworten muessen Text sein")
            ans = [a for a in ans if isinstance(a, str)]
        elif any(not a.strip() for a in ans):
            warn("answers", "leere Antwort")
        ci = q.get("correctIndices")
        gueltig_ci = False
        if not isinstance(ci, list) or not ci:
            fund("correctIndices", "Pflichtfeld fehlt oder ist keine nichtleere Liste")
        elif not all(isinstance(x, int) and not isinstance(x, bool) for x in ci):
            fund("correctIndices", "nur ganze Zahlen erlaubt")
        else:
            gueltig_ci = True
            for x in ci:
                if not 0 <= x < len(ans):
                    fund("correctIndices", "Index %d ausserhalb 0..%d" % (x, len(ans) - 1))
                    gueltig_ci = False
            if len(set(ci)) != len(ci):
                fund("correctIndices", "doppelte Indizes")
                gueltig_ci = False
        for feld, grenze, wert in (("category", MAX_CATEGORY_LENGTH, q.get("category")),
                                   ("question", MAX_QUESTION_LENGTH, q.get("question"))):
            if isinstance(wert, str) and laenge(wert) > grenze:
                fund(feld, "Text zu lang (%d > %d Zeichen)" % (laenge(wert), grenze))
        for ai, a in enumerate(ans):
            if laenge(a) > MAX_ANSWER_LENGTH:
                fund("answers[%d]" % ai, "Text zu lang (%d > %d Zeichen)" % (laenge(a), MAX_ANSWER_LENGTH))
        expl = q.get("explanation")
        if expl is not None and not isinstance(expl, str):
            fund("explanation", "muss Text sein (oder fehlen)")
            expl = None
        if isinstance(expl, str) and laenge(expl) > MAX_EXPLANATION_LENGTH:
            fund("explanation", "Text zu lang (%d > %d Zeichen)" % (laenge(expl), MAX_EXPLANATION_LENGTH))

        # type-Konsistenz
        typ = q.get("type")
        if typ is not None:
            if typ in ALTTYPEN:
                warn("type", "%s wird beim Import zu MULTIPLE_CHOICE" % typ)
            elif typ not in TYPEN:
                fund("type", "unbekannter Typ %r (erlaubt: %s)" % (typ, ", ".join(TYPEN)))
            elif gueltig_ci:
                if typ == "SINGLE_CHOICE" and len(ci) != 1:
                    fund("type", "SINGLE_CHOICE braucht genau eine richtige Antwort, hat %d" % len(ci))
        else:
            ohne_typ += 1
        if gueltig_ci and len(ci) == len(ans) and len(ans) > 1:
            warn("correctIndices", "alle Antworten sind richtig")

        # Eindeutigkeit
        if isinstance(qid, str) and qid:
            if qid in ids:
                fund("id", "doppelt (auch in Eintrag %d)" % ids[qid])
            else:
                ids[qid] = idx
        qt = q.get("question")
        if isinstance(qt, str) and qt.strip():
            key = " ".join(qt.split())
            if key in fragen:
                fund("question", "Fragetext doppelt (auch in Eintrag %d)" % fragen[key])
            else:
                fragen[key] = idx

        # Formeln je Feld
        felder = [("question", qt)]
        felder += [("answers[%d]" % i, a) for i, a in enumerate(ans)]
        felder.append(("explanation", expl))
        for feld, text in felder:
            if isinstance(text, str):
                def melde(msg, ist_fund, feld=feld):
                    (fund if ist_fund else warn)(feld, msg)
                text_pruefen(text, melde)
    if ohne_typ:
        warnungen.append("%s: WARNUNG %d Fragen ohne Feld 'type' (Altformat), die App nimmt den Standardtyp"
                         % (pfad, ohne_typ))
    return funde, warnungen


def main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print("Aufruf: python3 -I tools/pruefe_formeln.py <quiz.json> [weitere.json ...]", file=sys.stderr)
        return 2
    gesamt = 0
    for pfad in argv[1:]:
        funde, warnungen = quiz_pruefen(pfad)
        for z in warnungen + funde:
            print(z)
        print("%s: %d Funde, %d Warnungen" % (pfad, len(funde), len(warnungen)))
        gesamt += len(funde)
    return 1 if gesamt else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
