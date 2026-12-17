/**
 * User help (Einführung and page help). One place for all texts, so they are
 * updated together with the features. Written for household members, not for
 * developers: what you see, what you can do, what happens then.
 */

export interface HelpSection {
  heading: string;
  points: string[];
}

export interface HelpTopic {
  key: string;
  title: string;
  /** Page the topic belongs to; used for "Seite öffnen". */
  route?: string;
  summary: string;
  sections: HelpSection[];
}

/** Scanning with the phone camera; shown for the intake and the contract page. */
const SCAN_SECTION = {
  heading: "Mit der Kamera scannen",
  points: [
    "„Foto aufnehmen“ öffnet am Handy die Kamera. Leg das Blatt auf einen Tisch, der sich gut davon abhebt (dunkles Holz ist ideal), und fotografiere möglichst von oben. Alle vier Ecken sollen zu sehen sein.",
    "„Aus Fotos wählen“ nimmt Bilder aus der Galerie, auch mehrere auf einmal. iPhone-Fotos (HEIC) gehen auch.",
    "Kontor schneidet jede Seite sofort zu und richtet sie gerade. „automatisch zugeschnitten“ heißt: nichts zu tun.",
    "„Ecken prüfen“ (gelb): Kontor war sich nicht sicher. Tippe die Seite an und zieh die vier Punkte auf die Ecken des Blatts, dann „Zuschneiden“. „Ganzes Foto“ nimmt das Bild ohne Zuschnitt.",
    "„Verbessert“ gleicht Schatten aus und macht das Papier weiß, gut zum Lesen. „Original“ lässt die Farben, wie sie sind. Du kannst das je Seite umschalten.",
    "Mit den Pfeilen änderst du die Reihenfolge, der Papierkorb löscht eine Seite.",
    "„Fertig: PDF erstellen“ macht aus allen Seiten eine PDF und legt sie in Paperless ab. Paperless erkennt den Text, danach liest Kontor die Angaben.",
    "Deine Fotos bleiben gespeichert, bis der Vertrag angelegt oder der Abgleich übernommen ist. „Verwerfen“ löscht sie sofort.",
  ],
};

export const FIRST_STEPS: { title: string; text: string; route?: string }[] = [
  {
    title: "Übersicht ansehen",
    text: "Die Startseite zeigt, was in den nächsten Wochen ansteht: welche Verträge du bald kündigen oder entscheiden solltest und wo noch Angaben fehlen.",
    route: "/",
  },
  {
    title: "Einen Vertrag öffnen",
    text: "Unter „Verträge“ findest du alle Verträge des Haushalts. Ein Klick öffnet den Vertrag mit Kosten, Kündigungstag und den Dokumenten dazu.",
    route: "/vertraege",
  },
  {
    title: "Einen neuen Vertrag aus einem PDF anlegen",
    text: "„Verträge → Aus Dokument anlegen“: Vertrag mit dem Handy scannen oder PDF hochladen, Kontor liest die Angaben, du prüfst und legst den Vertrag an. Das ist der schnellste Weg.",
    route: "/vertraege/aus-dokument",
  },
  {
    title: "Eine Entscheidung festhalten",
    text: "Am Vertrag oben: „Behalten“, „Kündigen“ oder „Später entscheiden“. So weiß der ganze Haushalt, was beschlossen ist, und Kontor erinnert zur Wiedervorlage.",
  },
  {
    title: "Termine abhaken",
    text: "Unter „Termine“ stehen Kündigungstage und eigene Termine nach Monat. Erledigtes hakst du ab; die Erinnerung verschwindet dann auch in Super Productivity.",
    route: "/termine",
  },
];

export const GLOSSARY: { term: string; text: string }[] = [
  {
    term: "Kündigungstag",
    text: "Der letzte Tag, an dem die Kündigung beim Anbieter angekommen sein muss, damit sich der Vertrag nicht verlängert. Kontor berechnet ihn aus Beginn, Laufzeit und Kündigungsfrist.",
  },
  {
    term: "Ampel",
    text: "Rot: Kündigungstag in weniger als 30 Tagen. Gelb: in weniger als 90 Tagen. Grün: später. Grau: Kontor fehlen Angaben, um den Tag zu berechnen, oder der Vertrag ist nicht kündbar (Steuer, Gebühr).",
  },
  {
    term: "Vertragsart",
    text: "Zum Beispiel Hausrat, Strom oder Leasing. Sie bringt Vorschläge für Laufzeit und Frist mit und legt fest, welche Zusatzfelder ein Vertrag hat (etwa Versicherungssumme).",
  },
  {
    term: "Bereich",
    text: "Fasst Vertragsarten für die Auswertung zusammen, zum Beispiel Absicherung, Energie oder Business. Danach sind die Balken auf „Kosten“ und „Übersicht“ gruppiert.",
  },
  {
    term: "Vertragsnehmer",
    text: "Die Person, auf die der Vertrag läuft. Danach filtern und gruppieren die Listen.",
  },
  {
    term: "Bestätigung offen",
    text: "Das Kündigungsschreiben ist erfasst, die Bestätigung des Anbieters fehlt noch. Kontor erinnert nach 14 Tagen daran.",
  },
  {
    term: "Hochrechnung",
    text: "Schätzung, wie viel Strom, Gas oder Wasser bis zum Ende des Abrechnungsjahrs verbraucht wird und ob die Abschläge reichen. Grundlage sind deine Zählerstände.",
  },
  {
    term: "Pflege",
    text: "Verträge, bei denen Angaben fehlen: Beginn, Kündigungsfrist, Preis oder bei seltener Zahlung „Fällig am“. Ohne sie fehlen Kündigungstag, Kosten oder Liquiditätsvorschau.",
  },
  {
    term: "Fällig am",
    text: "Ein Tag, an dem der Vertrag bezahlt wird. Mit der Zahlungsweise (monatlich, jährlich …) weiß Kontor, wann jede weitere Zahlung kommt.",
  },
  {
    term: "Fundstelle",
    text: "Die Stelle im Dokument, aus der ein vorgeschlagener Wert stammt. „im Text zeigen“ markiert sie im erkannten Text.",
  },
  {
    term: "Paperless",
    text: "Das Archiv für alle Dokumente (Paperless-ngx). Kontor legt PDFs dort ab und zeigt sie am Vertrag an; die Datei selbst liegt nur in Paperless.",
  },
];

export const TOPICS: HelpTopic[] = [
  {
    key: "overview",
    title: "Übersicht",
    route: "/",
    summary: "Die Startseite: was jetzt wichtig ist, auf einen Blick.",
    sections: [
      {
        heading: "Was du siehst",
        points: [
          "Oben die laufenden Verträge und die Kosten pro Monat und Jahr. Ein Klick darauf öffnet die Vertragsliste.",
          "Der Zeitstrahl zeigt die Kündigungstage der nächsten zwölf Monate als Punkte, eingefärbt nach Ampel.",
          "„Fristen“: Verträge, die in den nächsten 90 Tagen gekündigt werden müssten, wenn du sie nicht behalten willst.",
          "„Pflege“: Verträge mit fehlenden Angaben und neue Vertragsdokumente, die noch auf einen Vertrag warten.",
          "„Sparpotenzial“: Sparhinweise mit der geschätzten Ersparnis pro Jahr, etwa eine mögliche Doppelversicherung, ein Abo, das niemand bestätigt hat, eine deutliche Preiserhöhung oder ein Preis über dem Vergleichswert. Ein Klick öffnet den Vertrag.",
          "„Kosten nach Bereich“: wofür das Geld geht. „Neu seit deinem letzten Blick“: was andere im Haushalt seitdem geändert haben.",
        ],
      },
      {
        heading: "Monatsmail",
        points: [
          "Am 1. jedes Monats um 7 Uhr schickt Kontor dir eine Mail an deine Anmelde-Adresse, mit dem, was du in Kontor sehen darfst.",
          "Darin: seltene Zahlungen ab 100 € in den nächsten sechs Wochen (monatliche Beiträge nicht, die kennst du), Kündigungstage und Termine der nächsten 60 Tage mit dem Stand deiner Entscheidung, die größten Sparhinweise und Verträge, bei denen Angaben fehlen. Jeder Eintrag hat einen Link zum Vertrag.",
          "Konten mit der Rolle „Eingeschränkt“ bekommen keine Monatsmail.",
        ],
      },
      {
        heading: "Was du tun kannst",
        points: [
          "Auf einen Vertrag in „Fristen“ klicken und oben eine Entscheidung festhalten.",
          "Einen Balken in „Kosten nach Bereich“ anklicken: Die Vertragsliste zeigt genau diese Verträge.",
          "Einen Eintrag in „Pflege“ öffnen und die fehlenden Angaben ergänzen, am einfachsten mit dem Vertragsdokument („Mit Vertrag abgleichen“).",
        ],
      },
    ],
  },
  {
    key: "contracts",
    title: "Verträge",
    route: "/vertraege",
    summary: "Alle Verträge des Haushalts mit Kosten und Kündigungstag.",
    sections: [
      {
        heading: "Finden",
        points: [
          "Oben wählst du „Laufend“, „Fristen bald“, „Angaben fehlen“ oder „Gekündigt & beendet“. Daneben die Suche nach Titel, Anbieter oder Nummer.",
          "Filter nach Person, Vertragsart und Bereich. „Filter zurücksetzen“ zeigt wieder alles.",
          "„Gruppierung“ fasst nach Vertragsnehmer, Art, Bereich oder Anbieter zusammen, mit Zwischensummen.",
          "„Spalten“ blendet Spalten ein oder aus. Mit „Speichern“ merkst du dir eine Ansicht unter einem Namen.",
        ],
      },
      {
        heading: "Anlegen",
        points: [
          "„Aus Dokument anlegen“: PDF hochladen oder aus Paperless wählen, Kontor schlägt die Angaben vor. Empfohlen.",
          "„Neuer Vertrag“: alles von Hand eintragen. Pflicht ist nur die Bezeichnung.",
        ],
      },
    ],
  },
  {
    key: "contract",
    title: "Ein Vertrag",
    summary: "Alles zu einem Vertrag: Kosten, Kündigungstag, Entscheidung, Dokumente.",
    sections: [
      {
        heading: "Oben",
        points: [
          "Drei Kacheln auf einen Blick: der Beitrag so, wie er abgebucht wird (z. B. „1.150,85 € jährlich“, darunter der Monatswert), die nächste Zahlung und der Kündigungstag mit Ampel.",
          "Darunter der nächste sinnvolle Schritt und deine Entscheidung.",
          "Grünblaue Sparhinweise zeigen, wo sich etwas sparen lässt, mit der geschätzten Ersparnis. „Ausblenden“, wenn der Hinweis nicht passt; bei „Nutzt ihr das noch?“ bestätigt „Ja, behalten“ die Nutzung.",
          "Bei Verträgen, die du im Voraus bezahlst (etwa jährlich), legt Kontor den Kündigungstag vor das Ende des bezahlten Zeitraums, auch wenn der Vertrag rechtlich früher kündbar wäre. Fehlt der Vertragsbeginn, rechnet Kontor das Vertragsjahr ab „Fällig am“ und schreibt „angenommen“ dazu.",
          "Entscheidung: „Behalten“, „Kündigen“ oder „Später entscheiden“, mit Notiz und optional einer Wiedervorlage. Zur Wiedervorlage erinnert Kontor wie an einen Kündigungstag.",
        ],
      },
      {
        heading: "Die Reiter",
        points: [
          "Überblick: alle Angaben zum Lesen, in Blöcken: Laufzeit und Kündigung, Zahlung, Vertragsdaten, Angaben der Vertragsart, Notizen. „fehlt“ markiert, was Kontor für Fristen oder Zahlungen noch braucht. Vertrags-, Kunden- und Mandatsnummer kopierst du mit dem kleinen Symbol daneben.",
          "„Bearbeiten“ (oben oder an einem Block) öffnet das Formular, beim Block direkt an der richtigen Stelle. „Änderungen speichern“ oder „Abbrechen“ führt zurück zur Ansicht. „Privat“ (unter Vertragsdaten) zeigt den Vertrag nur Verwaltern und beteiligten Personen.",
          "Preise: der Preisverlauf. Eine Erhöhung trägst du als neuen Preis mit Datum ein; der alte bleibt sichtbar.",
          "Termine: Kündigungstag und eigene Termine wie TÜV, Wartung oder Ende einer Preisgarantie.",
          "Verlauf: wer wann was geändert hat.",
          "Dokumente: mit der Kamera scannen, PDFs hochladen oder aus Paperless verknüpfen. Ein Scan wird abgeglichen, sobald Paperless ihn verarbeitet hat. „Mit Vertrag abgleichen“ liest das Dokument und zeigt, wo es von den Angaben in Kontor abweicht.",
          "Tarifvergleich: Hermes sucht im Web zwei bis drei günstigere Tarife mit Quelle. Vorher siehst du genau, welche Angaben Kontor schickt (Vertragsart, PLZ, Verbrauch, Preis; kein Name, keine Vertragsnummer). Bei Strom und Gas ohne Zählerstände in Kontor trägst du den Jahresverbrauch von der letzten Abrechnung ein. Eine Suche dauert etwa fünf Minuten und kostet über Claude einige Dollar, deshalb startet sie nur auf Knopfdruck und nur durch Verwalter. Das Ergebnis ist Recherche, kein Angebot: vor einem Wechsel beim Anbieter prüfen.",
        ],
      },
      SCAN_SECTION,
      {
        heading: "Kündigen",
        points: [
          "Unter der Entscheidung: „Kündigungsschreiben“ erstellt einen Brief nach DIN 5008, passend für ein Fensterkuvert. Absender, Kündigungsadresse und Termin sind vorbelegt, der Text lässt sich ändern.",
          "„PDF herunterladen“ speichert nur den Brief. „Kündigung erfassen“ markiert den Vertrag zusätzlich als gekündigt, legt eine Kopie in Paperless ab und setzt einen Termin in 14 Tagen: Bis dahin sollte die Bestätigung da sein.",
          "Verschicken musst du selbst: Brief, E-Mail oder Kundenportal des Anbieters.",
          "Kommt die Bestätigung, klickst du „Bestätigung erhalten“ oder lädst sie im Reiter „Dokumente“ als „Kündigungsbestätigung“ hoch. Beides schließt den Termin.",
        ],
      },
      {
        heading: "Mit Vertrag abgleichen",
        points: [
          "Kontor liest das Dokument mit einem Sprachmodell auf dem eigenen Server; das dauert ein bis drei Minuten.",
          "„Weicht ab“: Kontor und Dokument nennen verschiedene Werte. Prüfe, welcher aktuell ist; ein alter Vertrag kann überholt sein. Nichts davon ist vorausgewählt.",
          "„Neu aus dem Dokument“: In Kontor noch leer. Sichere Werte sind vorausgewählt.",
          "„unsicher“ mit Hinweis heißt: genau hinsehen. „im Text zeigen“ springt zur Stelle im Dokument.",
          "„Fällig am“ liest Kontor aus Angaben wie „Hauptfälligkeit 01.03.“, „erste Rate am 15.04.2023“ oder „zum 15. eines Monats“. Steht kein Jahr dabei, nimmt Kontor das Jahr des Vertragsbeginns; für den Zahlungsplan zählt nur Tag und Monat. Ein Datum aus einem anderen Jahr im selben Rhythmus gilt als „Stimmt überein“.",
          "„Anbieter-Stammdaten“: Anschrift, Kündigungsanschrift, E-Mail, Telefon, Kundenportal, Gläubiger-ID und IBAN des Anbieters. Übernommen gelten sie für alle Verträge dieses Anbieters (Stammdaten → Anbieter). IBAN und Gläubiger-ID prüft Kontor auf die Prüfziffer. Die IBAN ist nie vorausgewählt, weil im Vertrag oft dein eigenes Konto steht.",
          "Übernommen wird nur, was angehakt ist. Jede Übernahme steht im Verlauf.",
        ],
      },
    ],
  },
  {
    key: "contract-new",
    title: "Neuer Vertrag (von Hand)",
    route: "/vertraege/neu",
    summary: "Einen Vertrag ohne Dokument erfassen.",
    sections: [
      {
        heading: "So geht's",
        points: [
          "Bezeichnung eintragen, Vertragsart wählen: Sie schlägt Laufzeit und Kündigungsfrist vor. Fehlt die passende Art, legst du sie mit „+ Neue Vertragsart“ direkt an.",
          "Für einen Kündigungstag braucht Kontor Beginn, Mindestlaufzeit, Verlängerung und Kündigungsfrist. Die Werte stehen im Vertrag oder in den Bedingungen.",
          "Den Preis trägst du nach dem Speichern im Reiter „Preise“ ein.",
          "Unter „Zahlung“: Zahlungsweise und „Fällig am“, also ein Tag, an dem bezahlt wird (z. B. 01.03. für die Kfz-Steuer). Daraus entstehen die Liquiditätsvorschau und bei Jahreszahlung der Kündigungstag.",
          "Steuern und Gebühren (Kfz-Steuer, Rundfunkbeitrag): Fristart „nicht kündbar“. Sie zählen bei den Kosten mit, brauchen aber keinen Kündigungstag.",
          "Unter „Steuer“: Kategorie und Anteil, wenn der Vertrag für die Steuererklärung zählt. Er erscheint dann auf der Seite „Steuern“.",
        ],
      },
    ],
  },
  {
    key: "intake",
    title: "Vertrag aus Dokument anlegen",
    route: "/vertraege/aus-dokument",
    summary: "Scannen oder PDF hochladen, Kontor liest die Angaben, du prüfst und legst an.",
    sections: [
      {
        heading: "Dokument in den Eingang",
        points: [
          "„Mit der Kamera scannen“: siehe unten. Das fertige PDF landet hier im Eingang.",
          "„Hochladen“: PDF oder Foto. Es wird mit dem Tag „Vertrag“ in Paperless abgelegt.",
          "„Aus Paperless wählen“: Suche nach Dokumenten, die schon im Archiv liegen.",
          "Dokumente, die in Paperless den Tag „vertrag-neu“ haben, erscheinen unter „In Paperless markiert“. „In den Eingang“ holt sie herüber.",
        ],
      },
      {
        heading: "Lesen und prüfen",
        points: [
          "Dokument links im Eingang wählen. Kontor bestimmt die Vertragsart und liest die Angaben; auf dem eigenen Server dauert das zwei bis vier Minuten.",
          "Titel, Vertragsart und Vertragsnehmer sind vorbelegt; alles lässt sich ändern. Wählst du eine andere Art, liest „Zusatzfelder für diese Art lesen“ deren Felder nach.",
          "Unter „Anbieter-Stammdaten“ stehen Anschrift, Kontakt, Gläubiger-ID und IBAN des Anbieters. Sie ergänzen beim Anbieter nur, was dort noch fehlt; Vorhandenes bleibt. Änderungen an vorhandenen Angaben machst du später mit „Mit Vertrag abgleichen“ oder unter Stammdaten → Anbieter.",
          "Zu den Angaben gehört auch „Fällig am“, wenn das Dokument einen Zahltag nennt (etwa die Hauptfälligkeit einer Versicherung). So steht die Zahlung gleich im richtigen Monat der Liquiditätsvorschau.",
          "Sichere, belegte Werte sind angehakt. „unsicher“ mit Hinweis heißt: genau hinsehen, „im Text zeigen“ zeigt die Stelle.",
          "„Vertrag anlegen“ öffnet danach den neuen Vertrag. Was fehlt, ergänzt du dort.",
        ],
      },
      SCAN_SECTION,
    ],
  },
  {
    key: "deadlines",
    title: "Termine",
    route: "/termine",
    summary: "Kündigungstage und eigene Termine nach Monat.",
    sections: [
      {
        heading: "So funktioniert es",
        points: [
          "Kündigungstage berechnet Kontor selbst und hält sie aktuell, wenn sich ein Vertrag ändert.",
          "Eigene Termine (TÜV, Wartung, Wiedervorlage) legst du am Vertrag im Reiter „Termine“ an.",
          "Erledigtes hakst du ab. Oben wechselst du zwischen „Offen“ und „Erledigt“; ein erledigter Termin lässt sich wieder öffnen.",
        ],
      },
      {
        heading: "Erinnerungen",
        points: [
          "Jeder offene Termin erscheint als Aufgabe in Super Productivity (Liste „Kontor“): 30 Tage vorher, 7 Tage vorher und am Tag selbst.",
          "Hakst du die Aufgabe dort ab, ist der Termin auch in Kontor erledigt, und umgekehrt.",
          "Jeden Morgen um 7 Uhr verschickt Kontor eine Mail mit allem, was ansteht (derzeit an Marco).",
        ],
      },
    ],
  },
  {
    key: "costs",
    title: "Kosten",
    route: "/kosten",
    summary: "Wofür das Geld des Haushalts geht.",
    sections: [
      {
        heading: "Was du siehst",
        points: [
          "Alle laufenden Verträge, umgerechnet auf einen Monat; dazu das Jahr. Verträge ohne Preis zählen nicht mit und werden extra genannt.",
          "„Zahlungen der nächsten 12 Monate“: was in welchem Monat wirklich abgebucht wird. Jährliche Zahlungen wie Kfz-Steuer oder Wartung stehen in ihrem Monat, so siehst du die dicken Brocken früh. Die gestrichelte Linie ist der Durchschnitt; ein Klick auf einen Monat zeigt die einzelnen Zahlungen.",
          "Damit eine Zahlung im richtigen Monat steht, braucht der Vertrag Zahlungsweise und „Fällig am“. Fehlt das Datum, steht der Vertrag unter der Vorschau. Monatliche Zahlungen ohne Datum rechnet Kontor zum Monatsersten.",
          "Nach Bereich, nach Vertragsnehmer, nach Zahlungsweg und die zehn größten Posten.",
          "Ein Klick auf einen Balken öffnet die Vertragsliste mit genau diesen Verträgen; bei den größten Posten den Vertrag selbst.",
        ],
      },
    ],
  },
  {
    key: "tax",
    title: "Steuern",
    route: "/steuern",
    summary: "Was ihr im Jahr für steuerlich relevante Verträge gezahlt habt, für die Steuererklärung.",
    sections: [
      {
        heading: "Vorbereiten",
        points: [
          "Am Vertrag unter „Steuer“ eine Kategorie wählen, etwa „Vorsorgeaufwendungen“ für die Haftpflicht oder „Werbungskosten“ fürs Internet.",
          "Zählt nur ein Teil, den Anteil in Prozent eintragen: beruflicher Anteil, Lohnanteil der Handwerkerrechnung oder der Haftpflichtanteil der Kfz-Versicherung.",
          "Oben auf der Seite schlägt Kontor passende Verträge vor. Anhaken und übernehmen, Anteile danach am Vertrag anpassen.",
        ],
      },
      {
        heading: "Was du siehst",
        points: [
          "Je Kategorie die Anlage der Steuererklärung (etwa Anlage Vorsorgeaufwand, Anlage N) und darunter je Person die Verträge mit dem Betrag, der zählt.",
          "„laut Konto“: Betrag aus dem Kontoabgleich, also tatsächlich abgebucht. „berechnet“: aus Preis und Zahlungsplan. Ein Kontoabgleich vorher macht die Zahlen genauer.",
          "Oben das Jahr wählen. Im laufenden Jahr sind Zahlungen bis Dezember vorausberechnet.",
          "„CSV“ lädt die Liste für eine Tabellenkalkulation herunter, „Drucken“ ergibt eine Übersicht zum Abhaken beim Ausfüllen in ELSTER.",
          "Kontor stellt nur zusammen. Was wirklich absetzbar ist und Höchstbeträge prüft ELSTER oder deine Steuerberatung.",
        ],
      },
    ],
  },
  {
    key: "consumption",
    title: "Verbrauch",
    route: "/verbrauch",
    summary: "Zählerstände erfassen, Verbrauch vergleichen, Nachzahlung früh erkennen.",
    sections: [
      {
        heading: "Einrichten (einmal)",
        points: [
          "Unter Stammdaten → Objekte einen Zähler anlegen: Typ „Zähler“, Sparte Strom, Gas, Wasser oder Wärme, als Kennung die Zählernummer.",
          "Am Energievertrag im Reiter „Angaben“ den Zähler als Objekt auswählen. Daher kommen Arbeitspreis, Grundpreis, Abschlag und das Abrechnungsjahr (ab Vertragsbeginn).",
          "Arbeitspreis und Abschlag trägst du am Vertrag unter „Preise“ ein (Art „Arbeitspreis“, „Grundpreis“, „Abschlag“) oder in den Zusatzfeldern des Energievertrags.",
        ],
      },
      {
        heading: "Zählerstand erfassen",
        points: [
          "Datum und Stand eintragen, „Erfassen“. Am Handy geht das direkt am Zähler.",
          "Ist der Stand kleiner als der letzte, fragt Kontor nach: Nach einem Zählerwechsel „Neuer Zähler“ ankreuzen, dann beginnt die Zählung neu und der Verbrauch läuft weiter.",
          "Je öfter du abliest, desto genauer wird die Hochrechnung; einmal im Monat oder Quartal reicht.",
        ],
      },
      {
        heading: "Was du siehst",
        points: [
          "Verbrauch pro Jahr, auch über Anbieterwechsel hinweg, weil die Stände am Zähler hängen. Ein heller Balken heißt: Jahr noch nicht vorbei.",
          "Hochrechnung: Aus dem Verbrauch seit Beginn des Abrechnungsjahrs rechnet Kontor den Jahresverbrauch hoch, mit Arbeitspreis und Grundpreis die Kosten, und vergleicht mit den Abschlägen. Rot heißt Nachzahlung, grün Guthaben.",
          "Gaszähler zeigen m³, abgerechnet wird in kWh. Kontor rechnet mit 10,5 kWh je m³; der genaue Wert steht auf der Gasrechnung.",
        ],
      },
    ],
  },
  {
    key: "masterdata",
    title: "Stammdaten: Personen, Anbieter, Objekte",
    route: "/stammdaten",
    summary: "Wer Verträge hat, mit wem sie bestehen und worauf sie sich beziehen.",
    sections: [
      {
        heading: "Die Reiter",
        points: [
          "Personen: alle im Haushalt, auch Kinder. Eine Person kann mit einem Benutzerkonto verknüpft sein; dann sieht sie ihre eigenen Verträge.",
          "Anbieter: Vertragspartner mit Kontakt, Kündigungsadresse und Kundenportal.",
          "Objekte: Haus, Auto, Zähler oder Gerät, auf das sich Verträge beziehen (etwa die Kfz-Versicherung zum Auto).",
          "„bearbeiten“ öffnet das Formular rechts; „löschen“ dürfen nur Verwalter.",
          "Vertragsarten, Bereiche und Prüfregeln haben eigene Reiter mit eigener Hilfe.",
        ],
      },
    ],
  },
  {
    key: "types",
    title: "Stammdaten: Vertragsarten",
    route: "/stammdaten?reiter=types",
    summary: "Welche Arten von Verträgen es gibt und welche Felder sie haben.",
    sections: [
      {
        heading: "Was eine Vertragsart festlegt",
        points: [
          "Den Bereich für die Auswertung.",
          "Standardfristen: Vorschläge für Mindestlaufzeit, Verlängerung und Kündigungsfrist, wenn ein neuer Vertrag dieser Art angelegt wird.",
          "Zusatzfelder: was nur diese Art hat, zum Beispiel Versicherungssumme oder Freikilometer. Kontor sucht diese Felder auch beim Lesen von Dokumenten.",
          "Vergleichswert: was ein Vertrag dieser Art üblicherweise kostet, pro Monat oder als Arbeitspreis in ct/kWh. Teurere Verträge bekommen einen Sparhinweis.",
        ],
      },
      {
        heading: "Ändern (nur Verwalter)",
        points: [
          "„Neue Vertragsart“ unter der Liste oder direkt am Vertrag über „+ Neue Vertragsart“.",
          "Zusatzfelder lassen sich umbenennen und neu sortieren. Felder, die in Verträgen schon Werte haben, lassen sich nicht entfernen oder im Typ ändern.",
          "Löschen geht nur, solange kein Vertrag die Art nutzt.",
        ],
      },
    ],
  },
  {
    key: "areas",
    title: "Stammdaten: Bereiche",
    route: "/stammdaten?reiter=areas",
    summary: "Die Gruppen für Kosten, Übersicht und Filter.",
    sections: [
      {
        heading: "So funktioniert es",
        points: [
          "Jede Vertragsart gehört zu einem Bereich. Danach sind die Balken auf „Kosten“ und „Übersicht“ gruppiert.",
          "Umbenennen wirkt sofort überall. Die Pfeile ändern die Reihenfolge in den Auswahllisten.",
          "Einen neuen Bereich legst du rechts an und ordnest ihn danach einer Vertragsart zu.",
          "Löschen geht nur, solange keine Vertragsart den Bereich nutzt. Ändern dürfen nur Verwalter.",
        ],
      },
    ],
  },
  {
    key: "emergency",
    title: "Stammdaten: Notfall",
    route: "/stammdaten?reiter=emergency",
    summary: "Eine Übersicht aller Verträge für den Notfallordner, als PDF zum Ausdrucken.",
    sections: [
      {
        heading: "Wozu",
        points: [
          "Wenn jemand im Haushalt ausfällt, muss ein anderer schnell wissen, welche Verträge es gibt, was sie kosten und wie man sie kündigt. Die Notfall-Übersicht fasst das auf Papier zusammen.",
          "Drin stehen alle laufenden und gekündigten Verträge, die du in Kontor siehst, sortiert nach Vertragsnehmer: Anbieter, Vertrags- und Kundennummer, Beitrag mit Zahlweg, Mandatsreferenz, Kontakt des Anbieters, Kündigungstag und wohin die Kündigung geht.",
          "Vorne stehen eure „Hinweise für den Notfall“ und wo die Daten liegen (Kontor, Paperless).",
        ],
      },
      {
        heading: "So geht's",
        points: [
          "„PDF herunterladen“, ausdrucken, in den Notfallordner legen. Nach größeren Änderungen neu ausdrucken; das Datum steht auf jeder Seite.",
          "„Hinweise für den Notfall“: kurz aufschreiben, wo der Ordner steht, wo das 1Password-Notfall-Kit liegt, wer Vollmachten hat und wen man zuerst anruft. Ändern dürfen nur Verwalter.",
          "Keine Passwörter, PINs oder TANs eintragen. Kontor speichert keine, und das Papier liegt offen im Ordner.",
          "Kontakt und Kündigungsanschrift kommen aus Stammdaten → Anbieter. Fehlen sie, hilft „Mit Vertrag abgleichen“ am Vertrag: Kontor schlägt sie aus dem Dokument vor.",
        ],
      },
    ],
  },
  {
    key: "claude",
    title: "Stammdaten: Claude",
    route: "/stammdaten?reiter=claude",
    summary: "Claude kann deine Verträge, Fristen und Kosten lesen und Fragen dazu beantworten.",
    sections: [
      {
        heading: "Wozu",
        points: [
          "Du fragst Claude in normaler Sprache, zum Beispiel „Was läuft im Dezember aus?“, „Welche Verträge kann ich bis Ende März kündigen?“ oder „Was kosten uns die Versicherungen im Jahr?“.",
          "Claude liest nur. Es kann in Kontor nichts ändern, nichts kündigen und nichts löschen.",
          "Claude sieht dieselben Verträge wie die Person, die den Zugang angelegt hat. Kontoumsätze, Mandatsreferenzen und Bankdaten der Anbieter gibt Kontor nicht heraus.",
        ],
      },
      {
        heading: "So richtest du es ein",
        points: [
          "Leg für jedes Gerät einen eigenen Zugang an, zum Beispiel „MacBook“. Den Zugang anlegen dürfen nur Verwalter.",
          "Kopier den Befehl, der danach erscheint, und führ ihn im Terminal aus. Das Token steht nur dieses eine Mal da.",
          "Kontor liegt hinter Cloudflare Access. Für Claude brauchst du deshalb zusätzlich ein Service-Token aus Cloudflare. Trag dessen Client-ID und Secret an den markierten Stellen im Befehl ein.",
          "Gerät verloren oder verkauft? Lösch den Zugang hier, dann kommt Claude auf diesem Gerät nicht mehr an Kontor.",
        ],
      },
    ],
  },
  {
    key: "rules",
    title: "Stammdaten: Prüfregeln",
    route: "/stammdaten?reiter=rules",
    summary: "Gelbe Hinweise am Vertrag, wenn Laufzeit oder Frist auffällig sind.",
    sections: [
      {
        heading: "So funktioniert es",
        points: [
          "Trifft eine aktive Regel auf einen Vertrag zu, steht ihr Hinweistext gelb auf der Vertragsseite. Das ist keine Rechtsberatung, sondern ein Anlass, genauer hinzusehen.",
          "Unter jeder Regel siehst du, auf welche laufenden Verträge sie gerade zutrifft. Ein Klick öffnet den Vertrag.",
          "Der Schalter oben rechts stellt eine Regel an oder aus. Ausgeschaltet zeigt Kontor weiter, welche Verträge betroffen wären, aber keinen Hinweis am Vertrag.",
        ],
      },
      {
        heading: "Anpassen",
        points: [
          "„Regel bearbeiten“: Name, Hinweistext, Stichtag, höchste Kündigungsfrist und ausgenommene Bereiche ändern. Nach dem Speichern siehst du sofort, welche Verträge jetzt betroffen sind.",
          "„Auf Vorgabe zurücksetzen“ stellt Name, Text und Einstellungen wieder her, wie Kontor sie mitbringt.",
          "Ändern dürfen nur Verwalter; alle anderen sehen die Regeln.",
        ],
      },
      {
        heading: "Sparhinweise",
        points: [
          "„Doppelversicherung“: zwei laufende Verträge derselben Art für dieselbe Person oder dasselbe Objekt (bei Fahrzeugen zählt das Objekt). Einstellbar: welche Bereiche geprüft werden.",
          "„Nutzung nachfragen“: Abos und Mitgliedschaften, bei denen seit 12 Monaten niemand „Behalten“ entschieden hat. „Ja, behalten“ am Vertrag bestätigt die Nutzung für ein weiteres Jahr.",
          "„Preiserhöhung“: die festen Kosten sind laut Preisverlauf um mehr als 10 % gegenüber vor 12 Monaten gestiegen.",
          "„Preis über Vergleichswert“: teurer als der Vergleichswert der Vertragsart (Stammdaten → Vertragsarten).",
          "Am Vertrag lässt sich jeder Sparhinweis ausblenden. Preis-Hinweise kommen wieder, wenn sich der Preis danach ändert.",
        ],
      },
    ],
  },
  {
    key: "bank",
    title: "Kontoabgleich",
    route: "/kontoabgleich",
    summary: "Kontoumsätze einlesen und die Abbuchungen den Verträgen zuordnen.",
    sections: [
      {
        heading: "So geht's",
        points: [
          "Im Online-Banking die Umsätze als CSV-Datei exportieren, am besten die letzten 13 Monate: Dann sind auch jährliche Zahlungen wie Kfz-Steuer oder Wartung dabei. DKB und C24 funktionieren, die meisten anderen Banken auch.",
          "Dateien unter „CSV-Dateien auswählen“ hochladen, auch mehrere auf einmal (etwa beide Konten).",
          "Kontor sucht zu jeder Abbuchung den Vertrag: über die Mandatsreferenz, die IBAN oder Gläubiger-ID des Anbieters oder den Namen. Bei „erkannt über Name“ kurz prüfen, ob es wirklich der richtige Vertrag ist.",
        ],
      },
      {
        heading: "Vorschläge prüfen",
        points: [
          "Je Vertrag schlägt Kontor Zahlungsweise, „Fällig am“, Mandatsreferenz und bei abweichendem Betrag einen neuen Preis vor. Angehakt wird übernommen; was schon so in Kontor steht, erscheint nicht.",
          "Rot markiert: Der Vertrag ist gekündigt, aber es wird weiter abgebucht.",
          "„Wiederkehrende Abbuchungen ohne Vertrag“: Lastschriften und regelmäßige Zahlungen, die Kontor keinem Vertrag zuordnen konnte. Du kannst sie einem Vertrag zuordnen oder einen neuen Vertrag anlegen.",
        ],
      },
      {
        heading: "Was gespeichert wird",
        points: [
          "Nur die Abbuchungen der Verträge, die du übernimmst. Alle anderen Umsätze verwirft Kontor sofort.",
          "Nach dem Übernehmen kennt Kontor die Mandatsreferenz; beim nächsten Einlesen klappt die Zuordnung dann automatisch.",
        ],
      },
    ],
  },
  {
    key: "wallos",
    title: "Wallos-Import",
    route: "/wallos",
    summary: "Abos aus Wallos nach Kontor übernehmen.",
    sections: [
      {
        heading: "So geht's",
        points: [
          "In Wallos die Abos exportieren und die Datei hier hochladen.",
          "Kontor zeigt je Abo, ob es schon einen passenden Vertrag gibt, und schlägt Vertragsart, Anbieter und Person vor.",
          "Neue Verträge anlegen oder bestehende um leere Felder ergänzen; danach Beginn und Fristen am besten aus dem Vertragsdokument ergänzen.",
        ],
      },
    ],
  },
  {
    key: "account",
    title: "Anmelden und Sicherheit",
    summary: "Passwort, Passkey und Authenticator-App.",
    sections: [
      {
        heading: "Anmelden",
        points: [
          "Erst E-Mail und Passwort, dann der zweite Schritt: Passkey (Face ID, Touch ID, Windows Hello) oder ein Code aus der Authenticator-App.",
          "Eine Anmeldung gilt 30 Tage auf diesem Gerät.",
          "Nach fünf falschen Passwörtern in 15 Minuten ist die Anmeldung kurz gesperrt.",
          "Bei der Einrichtung zeigt Kontor einmalig Wiederherstellungscodes. Gut aufbewahren, zum Beispiel in 1Password: Sie helfen, wenn Handy oder Passkey fehlen.",
        ],
      },
      {
        heading: "Wer was darf",
        points: [
          "Verwalter: alles, auch Löschen, Vertragsarten, Bereiche und Prüfregeln ändern, Benutzer anlegen.",
          "Mitglied: sieht alle Verträge außer privaten anderer; bearbeitet Verträge, an denen die eigene Person beteiligt ist oder für die es zuständig ist; legt Verträge an und pflegt Stammdaten.",
          "Eingeschränkt: sieht nur die eigenen Verträge und kann nichts ändern.",
        ],
      },
    ],
  },
];

/** Topic for the current page; Stammdaten tabs have their own topics. */
export function topicFor(pathname: string, search: string): HelpTopic | undefined {
  const tab = new URLSearchParams(search).get("reiter");
  let key = "overview";
  if (pathname === "/vertraege/aus-dokument") key = "intake";
  else if (pathname === "/vertraege/neu") key = "contract-new";
  else if (pathname.startsWith("/vertraege/")) key = "contract";
  else if (pathname.startsWith("/vertraege")) key = "contracts";
  else if (pathname.startsWith("/termine")) key = "deadlines";
  else if (pathname.startsWith("/kosten")) key = "costs";
  else if (pathname.startsWith("/verbrauch")) key = "consumption";
  else if (pathname.startsWith("/steuern")) key = "tax";
  else if (pathname.startsWith("/stammdaten"))
    key =
      tab === "types" || tab === "areas" || tab === "rules" || tab === "emergency" || tab === "claude"
        ? tab
        : "masterdata";
  else if (pathname.startsWith("/wallos")) key = "wallos";
  else if (pathname.startsWith("/kontoabgleich")) key = "bank";
  else if (pathname.startsWith("/hilfe")) return undefined;
  return TOPICS.find((t) => t.key === key);
}
