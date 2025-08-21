<template>
  <div class="flex justify-center">
    <div
      class="ml-0 lg:ml-72 xl:ml-36 2xl:ml-0 max-w-[932px] min-w-[932px] px-4 py-8 flex-1 flex flex-col gap-12 print:ml-0 print:max-w-[816px] print:min-w-[816px]">
      <ClientOnly>
        <LazyLibraryTiptapEditor :content="content" />
      </ClientOnly>
    </div>
  </div>
</template>

<script lang="ts" setup>
import type { ContentBlock } from '~/types/content'

const content: ContentBlock[] = [
  {
    position: '0|i00000:',
    type: 'Paragraph',
    level: null,
    content: 'Ab 25€ pro Jahr',
    id: 1,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612101Z',
    updated_at: '2025-08-13T14:38:34.612105Z'
  },
  {
    position: '0|i0000g:',
    type: 'List',
    level: null,
    content:
      '- Jährlich 4,4 % des Mietkautionsbetrags\n- Mindestjahresbeitrag 25 EUR',
    id: 2,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612106Z',
    updated_at: '2025-08-13T14:38:34.612106Z'
  },
  {
    position: '0|i0000w:',
    type: 'Heading',
    level: 1,
    content: '# Mietkautionsversicherung',
    id: 3,
    target_type: 'SnapshotHeading',
    target_id: 687,
    created_at: '2025-08-13T14:38:34.612107Z',
    updated_at: '2025-08-13T14:38:34.612107Z'
  },
  {
    position: '0|i0001c:',
    type: 'Paragraph',
    level: null,
    content: 'Mietbürgschaft statt Kaution',
    id: 4,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612108Z',
    updated_at: '2025-08-13T14:38:34.612108Z'
  },
  {
    position: '0|i0001s:',
    type: 'Paragraph',
    level: null,
    content:
      '[Jetzt berechnen](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/rechner/)',
    id: 5,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612109Z',
    updated_at: '2025-08-13T14:38:34.612109Z'
  },
  {
    position: '0|i00028:',
    type: 'Paragraph',
    level: null,
    content:
      '[Zur Beratung](https://www.allianz.de/technical/modal-window/recht-und-eigentum/mietkaution/_jcr_content/root/modal_window_draggab/)',
    id: 6,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612110Z',
    updated_at: '2025-08-13T14:38:34.612110Z'
  },
  {
    position: '0|i0002o:',
    type: 'Paragraph',
    level: null,
    content: 'Ab 25€ pro Jahr',
    id: 7,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612110Z',
    updated_at: '2025-08-13T14:38:34.612111Z'
  },
  {
    position: '0|i00034:',
    type: 'List',
    level: null,
    content:
      '- Jährlich 4,4 % des Mietkautionsbetrags\n- Mindestjahresbeitrag 25 EUR',
    id: 8,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612111Z',
    updated_at: '2025-08-13T14:38:34.612111Z'
  },

  {
    position: '0|i00040:',
    type: 'Heading',
    level: 2,
    content: '## Ihre Übersicht',
    id: 10,
    target_type: 'SnapshotHeading',
    target_id: 688,
    created_at: '2025-08-13T14:38:34.612113Z',
    updated_at: '2025-08-13T14:38:34.612113Z'
  },
  {
    position: '0|i0004g:',
    type: 'List',
    level: null,
    content:
      '- [Erklärung](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/#erklaerung)\n- [Leistungen &amp; Vorteile](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/#leistungen-vorteile)\n- [Kosten](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/#kosten)\n- [Wann zahlt Versicherung?](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/#wann-zahlt-sie)\n- [Abschluss](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/#abschluss)\n- [Häufige Fragen](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/#haeufige-fragen)',
    id: 11,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612114Z',
    updated_at: '2025-08-13T14:38:34.612114Z'
  },
  {
    position: '0|i0004w:',
    type: 'Paragraph',
    level: null,
    content: 'Mehr',
    id: 12,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612115Z',
    updated_at: '2025-08-13T14:38:34.612115Z'
  },
  {
    position: '0|i0005c:',
    type: 'Paragraph',
    level: null,
    content: 'Mehr',
    id: 13,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612115Z',
    updated_at: '2025-08-13T14:38:34.612116Z'
  },
  {
    position: '0|i0005s:',
    type: 'List',
    level: null,
    content:
      '- [Leistungen &amp; Vorteile](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/#leistungen-vorteile)\n- [Kosten](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/#kosten)\n- [Wann zahlt Versicherung?](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/#wann-zahlt-sie)\n- [Abschluss](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/#abschluss)\n- [Häufige Fragen](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/#haeufige-fragen)',
    id: 14,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612116Z',
    updated_at: '2025-08-13T14:38:34.612116Z'
  },
  {
    position: '0|i00068:',
    type: 'Paragraph',
    level: null,
    content:
      '[Jetzt berechnen](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/rechner/)',
    id: 15,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612117Z',
    updated_at: '2025-08-13T14:38:34.612117Z'
  },
  {
    position: '0|i0006o:',
    type: 'Heading',
    level: 2,
    content: '## Mietkautionsversicherung: Das Wichtigste in Kürze',
    id: 16,
    target_type: 'SnapshotHeading',
    target_id: 689,
    created_at: '2025-08-13T14:38:34.612118Z',
    updated_at: '2025-08-13T14:38:34.612118Z'
  },
  {
    position: '0|i00074:',
    type: 'List',
    level: null,
    content:
      '- Eine Mietkaution oder Mietsicherheit dient Vermieterinnen und Vermietern als **Absicherung gegen Forderungen aus dem Mietverhältnis**. Mit diesem Geld decken sie z.&nbsp;B. offene Mieten, Nebenkostenzahlungen oder Reparaturkosten für Schäden am Mietobjekt.\n- Vermietende können per Gesetz **maximal drei Netto-Monatskaltmieten (d. h. Mieten ohne Nebenkosten)** als Mietkaution verlangen. Die Mietkaution ist von Mieterinnen und Mietern grundsätzlich als Geldsumme zu hinterlegen. Entweder in bar, als Überweisung – oder in Form einer Mietbürgschaft bzw. Kautionsbürgschaft.\n- Mit der Allianz Mietkaution bieten wir Ihnen eine solche Mietkautionsbürgschaft in Form einer [privaten Mietkautionsversicherung](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/#erklaerung)&nbsp;schon ab [25 Euro Mindestbeitrag pro Jahr](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/#kosten). Für mehr Sicherheit und Flexibilität.',
    id: 17,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612118Z',
    updated_at: '2025-08-13T14:38:34.612119Z'
  },
  {
    position: '0|i0007k:',
    type: 'Heading',
    level: 2,
    content: '## Die ausgezeichnete Mietkautionsversicherung der&nbsp;Allianz',
    id: 18,
    target_type: 'SnapshotHeading',
    target_id: 690,
    created_at: '2025-08-13T14:38:34.612119Z',
    updated_at: '2025-08-13T14:38:34.612120Z'
  },
  {
    position: '0|i0008g:',
    type: 'Paragraph',
    level: null,
    content:
      'Focus Money zeichnete die Allianz Mietkaution als Beste Mietkautions-Police "auf erstes Anfordern" aus.',
    id: 20,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612121Z',
    updated_at: '2025-08-13T14:38:34.612121Z'
  },
  {
    position: '0|i0008w:',
    type: 'Paragraph',
    level: null,
    content:
      '"Auf erstes Anfordern" heißt: Bürgschaftsgeber wie Banken oder Versicherer zahlen nach einer Schadenmeldung des Vermietenden und einer kurzen Stellungnahmefrist für den Mietenden grundsätzlich an den Vermietenden. Voraussetzungen: Die Vorgaben aus der Bürgschaftserklärung der Mietkautionsversicherung sind erfüllt und ein offensichtlicher Rechtsmissbrauch des Vermietenden ist ausgeschlossen.',
    id: 21,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612122Z',
    updated_at: '2025-08-13T14:38:34.612122Z'
  },
  {
    position: '0|i0009c:',
    type: 'Paragraph',
    level: null,
    content:
      '[Jetzt berechnen](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/rechner/)',
    id: 22,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612123Z',
    updated_at: '2025-08-13T14:38:34.612123Z'
  },
  {
    position: '0|i0009s:',
    type: 'Paragraph',
    level: null,
    content:
      'Jetzt berechnen und online die "Beste Mietkautionspolice" abschließen.',
    id: 23,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612123Z',
    updated_at: '2025-08-13T14:38:34.612124Z'
  },
  {
    position: '0|i000a8:',
    type: 'Paragraph',
    level: null,
    content:
      '[Beratung vereinbaren](https://www.allianz.de/technical/modal-window/recht-und-eigentum/mietkaution/_jcr_content/root/modal_window_draggab/)',
    id: 24,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612124Z',
    updated_at: '2025-08-13T14:38:34.612124Z'
  },
  {
    position: '0|i000ao:',
    type: 'Paragraph',
    level: null,
    content:
      'Sie haben Fragen zur Mietkautionsversicherung? Unsere Berater:innen sind gerne für Sie persönlich da.',
    id: 25,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612125Z',
    updated_at: '2025-08-13T14:38:34.612125Z'
  },
  {
    position: '0|i000b4:',
    type: 'Paragraph',
    level: null,
    content: 'Unsere Kunden und Kundinnen haben uns bewertet',
    id: 26,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612126Z',
    updated_at: '2025-08-13T14:38:34.612126Z'
  },
  {
    position: '0|i000bk:',
    type: 'Paragraph',
    level: null,
    content:
      'Hohe Kundenzufriedenheit bei der Allianz Mietkautionsversicherung',
    id: 27,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612126Z',
    updated_at: '2025-08-13T14:38:34.612127Z'
  },
  {
    position: '0|i000cg:',
    type: 'Paragraph',
    level: null,
    content: '5/5',
    id: 29,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612128Z',
    updated_at: '2025-08-13T14:38:34.612128Z'
  },
  {
    position: '0|i000cw:',
    type: 'Paragraph',
    level: null,
    content:
      'Aus **12** Bewertungen bei [eKomi](https://www.ekomi.de/bewertungen-allianz-mietkautionsversicherung.html)',
    id: 30,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612129Z',
    updated_at: '2025-08-13T14:38:34.612129Z'
  },
  {
    position: '0|i000dc:',
    type: 'Heading',
    level: 2,
    content: '## Erklärung: Was ist eine Mietkautionsversicherung?',
    id: 31,
    target_type: 'SnapshotHeading',
    target_id: 691,
    created_at: '2025-08-13T14:38:34.612130Z',
    updated_at: '2025-08-13T14:38:34.612130Z'
  },
  {
    position: '0|i000r4:',
    type: 'List',
    level: null,
    content:
      '- Alter Eltern: **33 und 37 Jahre**\n- 4-Zimmer-Wohnung in Hamburg\n- Kaltmiete: 1.700 EUR pro Monat\n- **Kautionssumme: 5.100 EUR**',
    id: 62,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612159Z',
    updated_at: '2025-08-13T14:38:34.612159Z'
  },
  {
    position: '0|i000ds:',
    type: 'Paragraph',
    level: null,
    content:
      'Eine private Mietkautionsversicherung ist eine Form der Mietbürgschaft für eine Wohnung. Hierfür hinterlegen Mieter oder Mieterin zu Beginn des Mietverhältnisses anstatt des oft üblichen Geldbetrags eine Bürgschaftsurkunde beim Vermietenden.',
    id: 32,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612130Z',
    updated_at: '2025-08-13T14:38:34.612131Z'
  },
  {
    position: '0|i000e8:',
    type: 'Paragraph',
    level: null,
    content:
      'Eine Mietbürgschaft oder Kautionsbürgschaft für Mieten sichert Vermieter:innen gegen Mietschäden ab. **Sie dient als sichere und vorteilhafte Alternative zur Barkaution oder Überweisung – gerade im Falle einer Bürgschaftsversicherung bzw. Mietkautionsversicherung.** Während Mieter:innen bei dieser Lösung ihr Geld behalten können, profitieren Vermieter:innen im Schadenfall von der Zahlungssicherheit des Bürgen (Bank oder Versicherer). Eine entsprechende Sicherheit bietet die Ausstellung einer Bürgschafts- oder [Kautionsversicherungsurkunde](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/#leistungen-vorteile) für die Versicherung der Mietkaution durch den jeweiligen Anbieter. Bei der Mietbürgschaft der Allianz Mietkaution erhalten Sie Ihre Bürgschaftsurkunde bereits innerhalb von 24 Stunden nach abgeschlossener Antragsprüfung.',
    id: 33,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612131Z',
    updated_at: '2025-08-13T14:38:34.612132Z'
  },
  {
    position: '0|i000eo:',
    type: 'Paragraph',
    level: null,
    content:
      '**Wichtig zu wissen: Kautionsversicherungen wie die Allianz Mietkaution sind für private Zwecke bestimmt.** Für gewerblich genutzte Mietobjekte bietet die Allianz eine Kautionsversicherung über [Allianz Trade](https://www.allianz-trade.de/clp/bond/sea/01-angebot.html) (ehemals Euler Hermes) an.',
    id: 34,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612132Z',
    updated_at: '2025-08-13T14:38:34.612133Z'
  },
  {
    position: '0|i000f4:',
    type: 'Heading',
    level: 2,
    content:
      '## Ihre Vorteile auf einen Blick: Das bietet Ihnen die Allianz Mietkaution',
    id: 35,
    target_type: 'SnapshotHeading',
    target_id: 692,
    created_at: '2025-08-13T14:38:34.612133Z',
    updated_at: '2025-08-13T14:38:34.612133Z'
  },
  {
    position: '0|i000fk:',
    type: 'Paragraph',
    level: null,
    content:
      'Statt die üblichen drei Monatsmieten als [Barkaution](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/barkaution/) zu überweisen, können Mieter:innen ihren Vermietenden bei Einzug die Bürgschaftsurkunde der Allianz Mietkaution als Nachweis für die Mietsicherheit übergeben.',
    id: 36,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612134Z',
    updated_at: '2025-08-13T14:38:34.612134Z'
  },
  {
    position: '0|i000gg:',
    type: 'Paragraph',
    level: null,
    content: 'Mehr finanzieller Spielraum',
    id: 38,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612135Z',
    updated_at: '2025-08-13T14:38:34.612136Z'
  },
  {
    position: '0|i000gw:',
    type: 'Paragraph',
    level: null,
    content:
      'Mietbürgschaft statt Barkaution: Mit der Allianz Mietkaution müssen Sie kein eigenes Geld für Ihre Mietsicherheit hinterlegen. Nutzen Sie diese Mittel lieber für Ihren Umzug, eine Renovierung oder neue&nbsp;Möbel.',
    id: 39,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612136Z',
    updated_at: '2025-08-13T14:38:34.612136Z'
  },

  {
    position: '0|i000hs:',
    type: 'Paragraph',
    level: null,
    content: 'Passend zur Lebenssituation',
    id: 41,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612138Z',
    updated_at: '2025-08-13T14:38:34.612138Z'
  },
  {
    position: '0|i000i8:',
    type: 'Paragraph',
    level: null,
    content:
      'Die Allianz Mietkaution eignet sich bestens für private Wohnraummietverhältnisse. Sie ist jederzeit ganz einfach durch Rückgabe der Bürgschaftsurkunde kündbar – und damit auch die optimale Übergangslösung für Ihre Mietkaution.',
    id: 42,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612139Z',
    updated_at: '2025-08-13T14:38:34.612139Z'
  },

  {
    position: '0|i000j4:',
    type: 'Paragraph',
    level: null,
    content: 'Schnell und zuverlässig',
    id: 44,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612140Z',
    updated_at: '2025-08-13T14:38:34.612140Z'
  },
  {
    position: '0|i000jk:',
    type: 'Paragraph',
    level: null,
    content:
      'In der Regel stellen wir die offizielle Bürgschaftsurkunde mit der Allianz als Bürge innerhalb von 24 Stunden nach Abschluss des Kautionsversicherungsvertrags aus. Damit steht Ihre Mietsicherheit schnell in voller Höhe zur Verfügung.',
    id: 45,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612141Z',
    updated_at: '2025-08-13T14:38:34.612141Z'
  },
  {
    position: '0|i000k0:',
    type: 'Paragraph',
    level: null,
    content:
      '[Jetzt berechnen](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/rechner/)',
    id: 46,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612142Z',
    updated_at: '2025-08-13T14:38:34.612142Z'
  },
  {
    position: '0|i000kg:',
    type: 'Paragraph',
    level: null,
    content:
      'Berechnen Sie hier den Beitrag für Ihre persönliche Mietkautionsversicherung.',
    id: 47,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612142Z',
    updated_at: '2025-08-13T14:38:34.612143Z'
  },
  {
    position: '0|i000kw:',
    type: 'Paragraph',
    level: null,
    content:
      '[Zur Beratung](https://www.allianz.de/technical/modal-window/recht-und-eigentum/mietkaution/_jcr_content/root/modal_window_draggab/)',
    id: 48,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612143Z',
    updated_at: '2025-08-13T14:38:34.612143Z'
  },
  {
    position: '0|i000lc:',
    type: 'Paragraph',
    level: null,
    content: 'Sie wollen eine Beratung? Wir helfen Ihnen gerne weiter.',
    id: 49,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612144Z',
    updated_at: '2025-08-13T14:38:34.612144Z'
  },
  {
    position: '0|i000ls:',
    type: 'Heading',
    level: 2,
    content: '## Beitragsbeispiele: Wie viel kostet die Allianz Mietkaution?',
    id: 50,
    target_type: 'SnapshotHeading',
    target_id: 693,
    created_at: '2025-08-13T14:38:34.612145Z',
    updated_at: '2025-08-13T14:38:34.612145Z'
  },
  {
    position: '0|i000m8:',
    type: 'Paragraph',
    level: null,
    content:
      'Die Kosten für die private Mietkautionsversicherung sind abhängig von der zu versichernden Kautionssumme. Der Versicherungsbeitrag liegt bei 4,4 Prozent der Kautionssumme. **Beispiel:** Bei einer Kautionssumme von 2.250,00 Euro kostet Sie die Kautionsversicherung jährlich 99 Euro pro Jahr. Das sind nicht einmal neun Euro Versicherungsbeitrag im Monat. Wie teuer eine Mietkautionsversicherung je nach Lebenssituation ist, sehen Sie in den nachfolgenden Preisbeispielen:',
    id: 51,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612145Z',
    updated_at: '2025-08-13T14:38:34.612146Z'
  },

  {
    position: '0|i000n4:',
    type: 'Paragraph',
    level: null,
    content: 'Studierende',
    id: 53,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612147Z',
    updated_at: '2025-08-13T14:38:34.612147Z'
  },
  {
    position: '0|i000nk:',
    type: 'Paragraph',
    level: null,
    content:
      '**39,60 Euro/ Jahr**\n**Der Preis für die Mietkautionsversicherung hängt von der zu versichernden Kautionssumme ab. Der Versicherungsbeitrag beträgt 4,4 % der Kautionssumme.**',
    id: 54,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612148Z',
    updated_at: '2025-08-13T14:38:34.612148Z'
  },
  {
    position: '0|i000o0:',
    type: 'Paragraph',
    level: null,
    content: 'Preisbeispiel gilt für:',
    id: 55,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612154Z',
    updated_at: '2025-08-13T14:38:34.612154Z'
  },
  {
    position: '0|i000og:',
    type: 'List',
    level: null,
    content:
      '- Alter: **19 Jahre**\n- 1-Zimmer-Wohnung in Karlsruhe\n- Kaltmiete: 450 EUR pro Monat\n- **Kautionssumme: 900 EUR**',
    id: 56,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612155Z',
    updated_at: '2025-08-13T14:38:34.612155Z'
  },
  {
    position: '0|i000ow:',
    type: 'Paragraph',
    level: null,
    content:
      '[Jetzt berechnen](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/rechner/)',
    id: 57,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612155Z',
    updated_at: '2025-08-13T14:38:34.612156Z'
  },
  {
    position: '0|i000ps:',
    type: 'Paragraph',
    level: null,
    content: 'Familien',
    id: 59,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612157Z',
    updated_at: '2025-08-13T14:38:34.612157Z'
  },
  {
    position: '0|i000q8:',
    type: 'Paragraph',
    level: null,
    content:
      '**224,40 Euro/ Jahr**\n**Der Preis für die Mietkautionsversicherung hängt von der zu versichernden Kautionssumme ab. Der Versicherungsbeitrag beträgt 4,4 % der Kautionssumme.**',
    id: 60,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612158Z',
    updated_at: '2025-08-13T14:38:34.612158Z'
  },
  {
    position: '0|i000qo:',
    type: 'Paragraph',
    level: null,
    content: 'Preisbeispiel gilt für:',
    id: 61,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612158Z',
    updated_at: '2025-08-13T14:38:34.612159Z'
  },
  {
    position: '0|i000rk:',
    type: 'Paragraph',
    level: null,
    content:
      '[Jetzt berechnen](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/rechner/)',
    id: 63,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612160Z',
    updated_at: '2025-08-13T14:38:34.612160Z'
  },
  {
    position: '0|i000sg:',
    type: 'Paragraph',
    level: null,
    content: 'Seniorinnen und Senioren',
    id: 65,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612161Z',
    updated_at: '2025-08-13T14:38:34.612162Z'
  },
  {
    position: '0|i000sw:',
    type: 'Paragraph',
    level: null,
    content:
      '**75,24 Euro/ Jahr**\n**Der Preis für die Mietkautionsversicherung hängt von der zu versichernden Kautionssumme ab. Der Versicherungsbeitrag beträgt 4,4 % der Kautionssumme.**',
    id: 66,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612162Z',
    updated_at: '2025-08-13T14:38:34.612162Z'
  },
  {
    position: '0|i000tc:',
    type: 'Paragraph',
    level: null,
    content: 'Preisbeispiel gilt für:',
    id: 67,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612163Z',
    updated_at: '2025-08-13T14:38:34.612163Z'
  },
  {
    position: '0|i000ts:',
    type: 'List',
    level: null,
    content:
      '- Alter: **67 Jahre**\n- 2-Zimmer-Wohung in Magdeburg\n- Kaltmiete: 570 EUR pro Monat\n- **Kautionssumme: 1.710 EUR**',
    id: 68,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612163Z',
    updated_at: '2025-08-13T14:38:34.612164Z'
  },
  {
    position: '0|i000u8:',
    type: 'Paragraph',
    level: null,
    content:
      '[Jetzt berechnen](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/rechner/)',
    id: 69,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612164Z',
    updated_at: '2025-08-13T14:38:34.612164Z'
  },
  {
    position: '0|i000v4:',
    type: 'Paragraph',
    level: null,
    content:
      'Allianz Mietkaution:&nbsp;Beitrag berechnen und online abschließen',
    id: 71,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612166Z',
    updated_at: '2025-08-13T14:38:34.612166Z'
  },
  {
    position: '0|i000w0:',
    type: 'Paragraph',
    level: null,
    content:
      'Mit unserem Mitkautionsversicherungs-Rechner können Sie den Beitrag für Ihre persönliche Mietkautionsversicherung selbst berechnen. Wenn Sie bequem online eine Kautionsversicherung abschließen, können Sie die Allianz Mietkaution direkt für Ihre neue Wohnung beantragen.',
    id: 73,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612167Z',
    updated_at: '2025-08-13T14:38:34.612167Z'
  },
  {
    position: '0|i000wg:',
    type: 'Paragraph',
    level: null,
    content:
      '[Jetzt berechnen](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/rechner/)',
    id: 74,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612168Z',
    updated_at: '2025-08-13T14:38:34.612168Z'
  },
  {
    position: '0|i000ww:',
    type: 'Paragraph',
    level: null,
    content:
      '[Beratung](https://www.allianz.de/technical/modal-window/recht-und-eigentum/mietkaution/_jcr_content/root/modal_window_draggab/)',
    id: 75,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612169Z',
    updated_at: '2025-08-13T14:38:34.612169Z'
  },
  {
    position: '0|i000xc:',
    type: 'Heading',
    level: 2,
    content: '## Wann zahlt die Allianz Mietkaution, wann nicht?',
    id: 76,
    target_type: 'SnapshotHeading',
    target_id: 694,
    created_at: '2025-08-13T14:38:34.612169Z',
    updated_at: '2025-08-13T14:38:34.612170Z'
  },
  {
    position: '0|i000xs:',
    type: 'Paragraph',
    level: null,
    content:
      'Im Schadenfall ist der Ablauf bei der Mietkautionsversicherung wie folgt: Vermieter:innen müssen ein spezielles Schadenformular der Deutschen Kautionskasse ausfüllen und zusammen mit ihrer Bürgschaftsurkunde einreichen. Doch in welchen Fällen zahlt die Mietkautionsversicherung?',
    id: 77,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612170Z',
    updated_at: '2025-08-13T14:38:34.612170Z'
  },
  {
    position: '0|i000y8:',
    type: 'Heading',
    level: 3,
    content: '### Die Mietkaution wird ausgezahlt, wenn ...',
    id: 78,
    target_type: 'SnapshotHeading',
    target_id: 695,
    created_at: '2025-08-13T14:38:34.612171Z',
    updated_at: '2025-08-13T14:38:34.612171Z'
  },
  {
    position: '0|i000yo:',
    type: 'List',
    level: null,
    content:
      '- Mietende die Miete schuldig bleiben.\n- Mietende Nebenkosten nicht bezahlen.\n- Mietende nach Ende des Mietverhältnisses von ihnen verursachte Schäden nicht begleichen.',
    id: 79,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612171Z',
    updated_at: '2025-08-13T14:38:34.612172Z'
  },
  {
    position: '0|i000z4:',
    type: 'Heading',
    level: 3,
    content: '### Die Mietkaution wird nicht ausgezahlt, wenn ...',
    id: 80,
    target_type: 'SnapshotHeading',
    target_id: 696,
    created_at: '2025-08-13T14:38:34.612172Z',
    updated_at: '2025-08-13T14:38:34.612172Z'
  },
  {
    position: '0|i000zk:',
    type: 'List',
    level: null,
    content:
      '- Mietende die Auszahlung der Kautionssumme fordern: Wir leisten nur an den Vermietenden.\n- Forderungen des Vermieters oder der Vermieterin offensichtlich rechtsmissbräuchlich sind.\n- Vermieter:innen für die Inanspruchnahme der Kaution nicht die Original-Bürgschaftsurkunde bzw. Kautionsversicherungsurkunde (erkennbar am Prägesiegel) einreichen.',
    id: 81,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612173Z',
    updated_at: '2025-08-13T14:38:34.612173Z'
  },
  {
    position: '0|i00100:',
    type: 'Heading',
    level: 2,
    content:
      '## Abgesichert dank Haftpflicht-, Hausrat- und Rechtsschutzversicherung',
    id: 82,
    target_type: 'SnapshotHeading',
    target_id: 697,
    created_at: '2025-08-13T14:38:34.612174Z',
    updated_at: '2025-08-13T14:38:34.612174Z'
  },
  {
    position: '0|i0010g:',
    type: 'Paragraph',
    level: null,
    content:
      '**Unser Tipp:** Denken Sie bei Mietschäden daran, den Schaden Ihrer Versicherung zu melden. So vermeiden Sie unter Umständen den Rückgriff auf Ihre Mietkaution und sparen bares Geld.',
    id: 83,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612174Z',
    updated_at: '2025-08-13T14:38:34.612175Z'
  },
  {
    position: '0|i0011c:',
    type: 'Paragraph',
    level: null,
    content: 'Diese Versicherungen können Mietschäden abfangen:',
    id: 85,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612176Z',
    updated_at: '2025-08-13T14:38:34.612176Z'
  },
  {
    position: '0|i0011s:',
    type: 'List',
    level: null,
    content:
      '- **Haftpflichtversicherung**: Schäden, die Sie als Mieter:in am Mietobjekt verursacht haben, sind oft über Ihre [private Haftpflichtversicherung](https://www.allianz.de/recht-und-eigentum/privat-haftpflichtversicherung/) gedeckt. Wenden Sie sich im Schadenfall direkt an Ihren Versicherer.\n- **Rechtsschutzversicherung**: Kommt es doch zu Streitigkeiten oder einer rechtlichen Auseinandersetzung mit Vermieterin oder Vermieter, hilft Ihnen Ihre [Immobilien-Rechtsschutzversicherung](https://www.allianz.de/recht-und-eigentum/rechtsschutzversicherung/immobilien/) weiter. Dieser Baustein wird oft als Ergänzung zur allgemeinen Rechtsschutzversicherung angeboten und übernimmt z. B. Anwaltsgebühren, Kosten für Sachverständige und Gutachten sowie Gerichtskosten.\n- **Hausratversicherung**:&nbsp;Die Hausratversicherung sichert Ihre losen Besitztümer ab, also alle Gegenstände, die nicht mit dem Wohngebäude verbunden sind.&nbsp;Sinnvoll ist eine [Hausratversicherung für Mieter und Mieterinnen](https://www.allianz.de/recht-und-eigentum/hausratversicherung/mietwohnung/) sowie Eigentümer:innen einer Immobilie.',
    id: 86,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612177Z',
    updated_at: '2025-08-13T14:38:34.612177Z'
  },
  {
    position: '0|i0012o:',
    type: 'Heading',
    level: 2,
    content: '## Kautionsversicherung abschließen: Diese Angaben benötigen Sie',
    id: 88,
    target_type: 'SnapshotHeading',
    target_id: 698,
    created_at: '2025-08-13T14:38:34.612178Z',
    updated_at: '2025-08-13T14:38:34.612178Z'
  },
  {
    position: '0|i00134:',
    type: 'Paragraph',
    level: null,
    content:
      'Für den Vertragsabschluss einer Allianz Mietkautionsversicherung erfragen wir einige Informationen zu Ihrer Person und Ihrem neuen Mietverhältnis. Wir prüfen dann, ob die Voraussetzungen erfüllt sind, um die Mietkautionsversicherung online abzuschließen:',
    id: 89,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612179Z',
    updated_at: '2025-08-13T14:38:34.612179Z'
  },
  {
    position: '0|i0013k:',
    type: 'Paragraph',
    level: null,
    content: '**Voraussetzungen für den Vertragsabschluss:**',
    id: 90,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612180Z',
    updated_at: '2025-08-13T14:38:34.612180Z'
  },
  {
    position: '0|i00140:',
    type: 'List',
    level: null,
    content:
      '- Mindestalter der Antragsteller:innen: 18 Jahre\n- Das Mietobjekt liegt in Deutschland\n- Nutzung des Mietobjekts für private Wohnzwecke\n- Gültige Bankverbindung und Erteilung einer SEPA-Lastschrift\n- Gute Bonität',
    id: 91,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612180Z',
    updated_at: '2025-08-13T14:38:34.612181Z'
  },
  {
    position: '0|i0014g:',
    type: 'Paragraph',
    level: null,
    content: '**Weitere Angaben für den Abschluss:**',
    id: 92,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612181Z',
    updated_at: '2025-08-13T14:38:34.612181Z'
  },
  {
    position: '0|i0014w:',
    type: 'List',
    level: null,
    content:
      '- Angaben zu den Mietenden\n- Angaben zum Mietobjekt\n- Angaben zum Vermietenden (ggf. zur Wohnungsverwaltung)\n- Datum des Mietbeginns',
    id: 93,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612182Z',
    updated_at: '2025-08-13T14:38:34.612182Z'
  },
  {
    position: '0|i0015c:',
    type: 'Heading',
    level: 2,
    content: '## Schritt für Schritt zu Ihrer Allianz Mietkaution',
    id: 94,
    target_type: 'SnapshotHeading',
    target_id: 699,
    created_at: '2025-08-13T14:38:34.612183Z',
    updated_at: '2025-08-13T14:38:34.612183Z'
  },
  {
    position: '0|i0015s:',
    type: 'Paragraph',
    level: null,
    content:
      'Wenn Sie einige wichtige Punkte beachten, haben Sie weniger Aufwand bei der Antragstellung für Ihre Mietkautionsversicherung.',
    id: 95,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612183Z',
    updated_at: '2025-08-13T14:38:34.612184Z'
  },
  {
    position: '0|i00168:',
    type: 'List',
    level: null,
    content:
      '1. **Einverständnis einholen:** Stimmen Sie sich mit Ihrem Vermieter oder Ihrer Vermieterin vorab zur Nutzung der Allianz Mietkaution als Mietsicherheit ab.\n2. **Exakte Dateneingabe**: Verwenden Sie bei der Antragstellung am besten Ihren Mietvertrag als Vorlage für die Eingabe aller erforderlichen Angaben.\n3. **Aktuelle Meldeadresse**: Geben Sie die in Ihrem Personalausweis aufgeführte Adresse als Meldeadresse für die Kautionsversicherung Ihrer Wohnung an.\n4. **SCHUFA-Prüfung**: Mit Ihrem Antrag erfolgt eine SCHUFA-Abfrage zu den antragstellenden Personen. Kommt diese in Verbindung mit unserer Risikoprüfung zu einem positiven Ergebnis, erhalten Sie den gewünschten Versicherungsschutz.\n5. **Bürgschaftsurkunde**: Nach positiver Prüfung erhalten Sie eine Bürgschaftsurkunde als Mietsicherheit. Diese ist im Original zur Übergabe an Ihren Vermietenden bestimmt.',
    id: 96,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612184Z',
    updated_at: '2025-08-13T14:38:34.612184Z'
  },
  {
    position: '0|i0016o:',
    type: 'Paragraph',
    level: null,
    content:
      '[Online abschliessen](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/rechner/)',
    id: 97,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612187Z',
    updated_at: '2025-08-13T14:38:34.612187Z'
  },
  {
    position: '0|i00174:',
    type: 'Paragraph',
    level: null,
    content: 'In wenigen Schritten zum Abschluss der Mietkaution.',
    id: 98,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612188Z',
    updated_at: '2025-08-13T14:38:34.612188Z'
  },
  {
    position: '0|i0017k:',
    type: 'Heading',
    level: 3,
    content: '### Versicherungsbedingungen und Dokumente',
    id: 99,
    target_type: 'SnapshotHeading',
    target_id: 700,
    created_at: '2025-08-13T14:38:34.612188Z',
    updated_at: '2025-08-13T14:38:34.612189Z'
  },
  {
    position: '0|i00180:',
    type: 'Paragraph',
    level: null,
    content:
      '[Versicherungsbedingungen anzeigen\\\\\n\\\\\nVersicherungsbedingungen schließen](https://www.allianz.de/recht-und-eigentum/mietkautionsversicherung/#)',
    id: 100,
    target_type: null,
    target_id: null,
    created_at: '2025-08-13T14:38:34.612189Z',
    updated_at: '2025-08-13T14:38:34.612189Z'
  }
]
</script>
