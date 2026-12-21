# UnlockGameData

## Formeln in Quizfragen (für Autoren)

Frage (`question`), jede Antwort (`answers`) und die Erklärung (`explanation`) können Formeln in
einer LaTeX-Teilmenge enthalten. Es gibt kein neues Feld und keine neue Formatversion.

### Kompatibilität

**Ältere App-Versionen (bis versionCode 14 / 1.5.1) kennen keine Formeln und zeigen den Rohtext**,
z. B. `$\frac{1}{2}$`. Die Download-Liste hat kein Feld „ab App-Version“, alte Apps sehen jedes Quiz.
Wo Unicode reicht (∀ ∃ ε ℝ x² aₙ), lieber Unicode schreiben, das sehen alle Versionen richtig.
LaTeX nur für Brüche, Summen/Integrale mit Grenzen, Wurzeln und verschachtelte Indizes verwenden.
Ein Text ohne `$` wird unverändert angezeigt.

### Schreibweise

- Inline im Text: `$x^2$`. Eigene zentrierte Zeile: `$$\sum_{n=0}^{\infty} q^n$$`.
- `$` öffnet nur, wenn direkt danach kein Leerzeichen folgt. `$` schließt nur, wenn direkt davor kein
  Leerzeichen steht und direkt danach keine Ziffer folgt. So bleiben „5$ und 10$“ normaler Text.
- Ein `$` ohne passendes Gegenstück bleibt Text. Ein wörtliches Dollarzeichen schreibt man `\$`
  (außerhalb und innerhalb von Formeln).
- Unicode in Formeln ist erlaubt: `$∀ ε > 0$`.
- Lange Formeln als `$$…$$` schreiben (Display-Formeln scrollen, Inline-Formeln brechen nicht um).
- Grenzen: eine Formel höchstens 300 Zeichen, Klammern höchstens 6 Ebenen tief, höchstens 20 Formeln
  je Text. Was darüber hinausgeht oder nicht lesbar ist, zeigt die App als Rohtext.

### Doppelte Backslashes im JSON

Im JSON muss **jeder Backslash doppelt** stehen:

```json
"question": "Welchen Wert hat $\\sum_{n=0}^{\\infty} \\left(\\frac{2}{3}\\right)^n$?"
```

Ein einfacher Backslash geht schief: `"\sum"` ist ungültiges JSON (die ganze Datei lässt sich nicht
importieren), `"\frac"` wird still zu Seitenvorschub + `rac`, ebenso `\beta`, `\theta`, `\nu`, `\right`.
Die App repariert solche Steuerzeichen innerhalb von Formeln zwar, aber nicht verlässlich genug, um sich
darauf zu stützen. Das Prüfskript meldet sie.

### Unterstützte Teilmenge

- Hoch/tief `^` `_` (mit `{}`), Strich `'`
- `\frac \dfrac \tfrac`, `\sqrt[n]{…}`, `\overline \bar`, `\text \mathrm`, `\mathbb{N Z Q R C}`
- `\sum \prod \int \oint \lim \max \min \sup \inf` mit Grenzen
- Griechische Buchstaben (`\alpha`, `\varepsilon`, `\Omega`, …)
- Funktionen `\sin \cos \tan \exp \ln \log \det \arg \deg`
- Relationen, Pfeile, Logik, Mengen: `\le \leq \ge \geq \neq \ne \approx \equiv \sim \ll \gg \to \rightarrow \leftarrow
  \mapsto \Rightarrow \Leftarrow \Leftrightarrow \implies \iff \forall \exists \in \notin \subset \subseteq
  \supset \supseteq \cup \cap \emptyset \setminus \land \lor \neg \wedge \vee`
- `\cdot \times \div \pm \mp \infty \partial \nabla \ldots \cdots \circ`
- `\left \right` (ohne Mitwachsen), Abstände `\, \; \quad \qquad`, Zeichen `\{ \} \| \% \$`

Nicht unterstützt (die Formel erscheint als Rohtext): Matrizen, `cases`, `align`, `\\`-Zeilenumbrüche,
Makros (`\newcommand`), Farben, Links, Bilder, `&`, alle anderen Befehle.

### Prüfskript

```
python3 -I tools/pruefe_formeln.py quizes/<datei>.json
```

Reines Python 3, nur Standardbibliothek, ändert nichts. Prüft: gültiges JSON, Pflichtfelder
(`id`, `category`, `question`, `answers`, `correctIndices`), `correctIndices` im Bereich der Antworten,
`type` passend zur Zahl richtiger Antworten, eindeutige `id` und eindeutiger Fragetext, und in den
Formeln Steuerzeichen (U+0008/9/A/C/D durch fehlende Doppel-Backslashes), unpaarige `$`, Befehle
außerhalb der Liste, `\mathbb` mit anderem Buchstaben, `\\`, `&`, unausgewogene Klammern, zu lange
oder zu tief verschachtelte Formeln. Rückgabe 0 = keine Funde (Warnungen, etwa fehlendes `type`
in Altdateien, sind erlaubt), 1 = Funde, 2 = falscher Aufruf. Die Befehlsliste steht als Konstante
`BEFEHLE` im Skript und muss mit `MathSymbols` in der App übereinstimmen.
