"""Initialization script for default brief section templates.

This script populates the database with predefined section templates that will be used when creating new briefs.
"""

import asyncio
import sys
from pathlib import Path
from typing import TypedDict

# Add the parent directory to sys.path to allow imports from src
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import async_session
from src.app.models.enums import LanguageEnum
from src.app.models.seo import SectionTemplate

# Define template texts for each section type
TEMPLATE_TEXTS = {
    "overview": """This SEO briefing aims to enhance the online visibility of page URL for the keyword {{focus_keyword}} page in the {{country}} region.

**Focus Keyword:** {{focus_keyword}}

**Live URL:** {{page_url}}

**Type:** {{page_type}}

**Country:** {{country}}

**Language:** {{language}}

Currently ranking **{{current_rank}}** in **{{country}}** for the keyword **{{focus_keyword}}** in **{{language}}** language search results.

*Note: Ranking data is based on the most recent SERP analysis and may change over time.*""",
    "keyword_analysis": """The keyword '{{focus_keyword}}' and other related keywords have been analyzed in comparison with the content of the top ranking competitors on Google, identifying how many times each keyword has been used on their pages, along with search intent, search volume, and keyword difficulty for each keyword.""",
    "competitor_analysis": """This section provides a comparative analysis of the top-ranking pages for '**{{focus_keyword}}**' It offers an overview of how competitors structure their content and use various elements to enhance SEO performance, highlighting successful strategies across the top pages.""",
    "seo_structure": """In this section, we examine the technical SEO elements necessary for this page to perform better in search engines. Analyzing components such as page title, meta description, heading hierarchy, keyword usage, and content optimization helps search engines better understand the page's content and enhances its visibility in search results.""",
    "content_analysis": """This section analyzes the content of the page, including headings, paragraphs, images, and other elements to determine how well it addresses the target keyword and topic. It identifies opportunities for improvement in content structure, readability, and keyword usage.""",
    "performance": """This section provides an overview of the page's performance metrics, including traffic, rankings, and engagement. It identifies trends and opportunities for improvement based on historical data.""",
}

# German translations
DE_TEMPLATE_TEXTS = {
    "overview": """Dieses SEO-Briefing zielt darauf ab, die Online-Sichtbarkeit der Seiten-URL für das Keyword {{focus_keyword}} in der Region {{country}} zu verbessern.

**Fokus-Keyword:** {{focus_keyword}}

**Live-URL:** {{page_url}}

**Typ:** {{page_type}}

**Land:** {{country}}

**Sprache:** {{language}}

Aktuell auf Rang **{{current_rank}}** in **{{country}}** für das Keyword **{{focus_keyword}}** in den **{{language}}** Sprachsuchergebnissen.

*Hinweis: Die Ranking-Daten basieren auf der neuesten SERP-Analyse und können sich im Laufe der Zeit ändern.*""",
    "keyword_analysis": """Das Keyword '{{focus_keyword}}' und andere verwandte Keywords wurden im Vergleich mit dem Inhalt der Top-Ranking-Wettbewerber auf Google analysiert, wobei ermittelt wurde, wie oft jedes Keyword auf deren Seiten verwendet wurde, zusammen mit Suchabsicht, Suchvolumen und Keyword-Schwierigkeit für jedes Keyword.""",
    "competitor_analysis": """Dieser Abschnitt bietet eine vergleichende Analyse der bestplatzierten Seiten für '**{{focus_keyword}}**'. Er gibt einen Überblick darüber, wie Wettbewerber ihre Inhalte strukturieren und verschiedene Elemente nutzen, um die SEO-Leistung zu verbessern, und hebt erfolgreiche Strategien auf den Top-Seiten hervor.""",
    "seo_structure": """In diesem Abschnitt untersuchen wir die technischen SEO-Elemente, die für diese Seite notwendig sind, um in Suchmaschinen besser zu performen. Die Analyse von Komponenten wie Seitentitel, Meta-Beschreibung, Überschriftenhierarchie, Keyword-Nutzung und Content-Optimierung hilft Suchmaschinen, den Inhalt der Seite besser zu verstehen und erhöht ihre Sichtbarkeit in den Suchergebnissen.""",
    "content_analysis": """Dieser Abschnitt analysiert den Inhalt der Seite, einschließlich Überschriften, Absätze, Bilder und andere Elemente, um festzustellen, wie gut sie das Ziel-Keyword und das Thema behandelt. Er identifiziert Verbesserungsmöglichkeiten in der Inhaltsstruktur, Lesbarkeit und Keyword-Nutzung.""",
    "performance": """Dieser Abschnitt bietet einen Überblick über die Leistungsmetriken der Seite, einschließlich Traffic, Rankings und Engagement. Er identifiziert Trends und Verbesserungsmöglichkeiten basierend auf historischen Daten.""",
}

# Czech translations
CS_TEMPLATE_TEXTS = {
    "overview": """Tento SEO briefing si klade za cíl zvýšit online viditelnost stránky URL pro klíčové slovo {{focus_keyword}} v regionu {{country}}.

**Klíčové slovo:** {{focus_keyword}}

**Živá URL:** {{page_url}}

**Typ:** {{page_type}}

**Země:** {{country}}

**Jazyk:** {{language}}

V současné době je na **{{current_rank}}** pozici v **{{country}}** pro klíčové slovo **{{focus_keyword}}** ve výsledcích vyhledávání v jazyce **{{language}}**.

*Poznámka: Údaje o pořadí jsou založeny na nejnovější analýze SERP a mohou se v průběhu času měnit.*""",
    "keyword_analysis": """Klíčové slovo '{{focus_keyword}}' a další související klíčová slova byla analyzována ve srovnání s obsahem nejlépe hodnocených konkurentů na Googlu, přičemž bylo zjištěno, kolikrát bylo každé klíčové slovo použito na jejich stránkách, spolu s vyhledávacím záměrem, objemem vyhledávání a obtížností klíčového slova pro každé klíčové slovo.""",
    "competitor_analysis": """Tato část poskytuje srovnávací analýzu nejlépe hodnocených stránek pro '**{{focus_keyword}}**'. Nabízí přehled o tom, jak konkurenti strukturují svůj obsah a používají různé prvky ke zlepšení výkonu SEO, a zdůrazňuje úspěšné strategie napříč nejlepšími stránkami.""",
    "seo_structure": """V této části zkoumáme technické prvky SEO nezbytné pro to, aby tato stránka lépe fungovala ve vyhledávačích. Analýza komponent, jako je titulek stránky, meta popis, hierarchie nadpisů, použití klíčových slov a optimalizace obsahu, pomáhá vyhledávačům lépe porozumět obsahu stránky a zvyšuje její viditelnost ve výsledcích vyhledávání.""",
    "content_analysis": """Tato část analyzuje obsah stránky, včetně nadpisů, odstavců, obrázků a dalších prvků, aby určila, jak dobře se zabývá cílovým klíčovým slovem a tématem. Identifikuje příležitosti ke zlepšení struktury obsahu, čitelnosti a použití klíčových slov.""",
    "performance": """Tato část poskytuje přehled o metrikách výkonu stránky, včetně návštěvnosti, hodnocení a zapojení. Identifikuje trendy a příležitosti ke zlepšení na základě historických dat.""",
}

# French translations
FR_TEMPLATE_TEXTS = {
    "overview": """Ce briefing SEO vise à améliorer la visibilité en ligne de l'URL de la page pour le mot-clé {{focus_keyword}} dans la région {{country}}.

**Mot-clé principal:** {{focus_keyword}}

**URL active:** {{page_url}}

**Type:** {{page_type}}

**Pays:** {{country}}

**Langue:** {{language}}

Actuellement classé **{{current_rank}}** dans **{{country}}** pour le mot-clé **{{focus_keyword}}** dans les résultats de recherche en langue **{{language}}**.""",
    "keyword_analysis": """Le mot-clé '{{focus_keyword}}' et d'autres mots-clés associés ont été analysés en comparaison avec le contenu des concurrents les mieux classés sur Google, identifiant combien de fois chaque mot-clé a été utilisé sur leurs pages, ainsi que l'intention de recherche, le volume de recherche et la difficulté du mot-clé pour chaque mot-clé.""",
    "competitor_analysis": """Cette section fournit une analyse comparative des pages les mieux classées pour '**{{focus_keyword}}**'. Elle offre un aperçu de la façon dont les concurrents structurent leur contenu et utilisent divers éléments pour améliorer les performances SEO, mettant en évidence les stratégies réussies sur les meilleures pages.""",
    "seo_structure": """Dans cette section, nous examinons les éléments techniques de SEO nécessaires pour que cette page performe mieux dans les moteurs de recherche. L'analyse des composants tels que le titre de la page, la méta-description, la hiérarchie des titres, l'utilisation des mots-clés et l'optimisation du contenu aide les moteurs de recherche à mieux comprendre le contenu de la page et améliore sa visibilité dans les résultats de recherche.""",
    "content_analysis": """Cette section analyse le contenu de la page, y compris les titres, les paragraphes, les images et d'autres éléments pour déterminer dans quelle mesure elle aborde le mot-clé cible et le sujet. Elle identifie les opportunités d'amélioration dans la structure du contenu, la lisibilité et l'utilisation des mots-clés.""",
    "performance": """Cette section fournit un aperçu des métriques de performance de la page, y compris le trafic, les classements et l'engagement. Elle identifie les tendances et les opportunités d'amélioration basées sur les données historiques.""",
}

# Spanish translations
ES_TEMPLATE_TEXTS = {
    "overview": """Este briefing de SEO tiene como objetivo mejorar la visibilidad online de la URL de la página para la palabra clave {{focus_keyword}} en la región de {{country}}.

**Palabra clave principal:** {{focus_keyword}}

**URL activa:** {{page_url}}

**Tipo:** {{page_type}}

**País:** {{country}}

**Idioma:** {{language}}

Actualmente en la posición **{{current_rank}}** en **{{country}}** para la palabra clave **{{focus_keyword}}** en los resultados de búsqueda en idioma **{{language}}**.""",
    "keyword_analysis": """La palabra clave '{{focus_keyword}}' y otras palabras clave relacionadas han sido analizadas en comparación con el contenido de los competidores mejor posicionados en Google, identificando cuántas veces se ha utilizado cada palabra clave en sus páginas, junto con la intención de búsqueda, el volumen de búsqueda y la dificultad de la palabra clave para cada palabra clave.""",
    "competitor_analysis": """Esta sección proporciona un análisis comparativo de las páginas mejor posicionadas para '**{{focus_keyword}}**'. Ofrece una visión general de cómo los competidores estructuran su contenido y utilizan varios elementos para mejorar el rendimiento SEO, destacando estrategias exitosas en las mejores páginas.""",
    "seo_structure": """En esta sección, examinamos los elementos técnicos de SEO necesarios para que esta página tenga un mejor rendimiento en los motores de búsqueda. El análisis de componentes como el título de la página, la meta descripción, la jerarquía de encabezados, el uso de palabras clave y la optimización de contenido ayuda a los motores de búsqueda a entender mejor el contenido de la página y mejora su visibilidad en los resultados de búsqueda.""",
    "content_analysis": """Esta sección analiza el contenido de la página, incluyendo encabezados, párrafos, imágenes y otros elementos para determinar qué tan bien aborda la palabra clave objetivo y el tema. Identifica oportunidades de mejora en la estructura del contenido, la legibilidad y el uso de palabras clave.""",
    "performance": """Esta sección proporciona una visión general de las métricas de rendimiento de la página, incluyendo tráfico, posicionamiento y engagement. Identifica tendencias y oportunidades de mejora basadas en datos históricos.""",
}

# Italian translations
IT_TEMPLATE_TEXTS = {
    "overview": """Questo briefing SEO mira a migliorare la visibilità online dell'URL della pagina per la parola chiave {{focus_keyword}} nella regione {{country}}.

**Parola chiave principale:** {{focus_keyword}}

**URL attivo:** {{page_url}}

**Tipo:** {{page_type}}

**Paese:** {{country}}

**Lingua:** {{language}}

Attualmente al **{{current_rank}}** posto in **{{country}}** per la parola chiave **{{focus_keyword}}** nei risultati di ricerca in lingua **{{language}}**.""",
    "keyword_analysis": """La parola chiave '{{focus_keyword}}' e altre parole chiave correlate sono state analizzate in confronto con il contenuto dei concorrenti meglio posizionati su Google, identificando quante volte ciascuna parola chiave è stata utilizzata nelle loro pagine, insieme all'intento di ricerca, al volume di ricerca e alla difficoltà della parola chiave per ciascuna parola chiave.""",
    "competitor_analysis": """Questa sezione fornisce un'analisi comparativa delle pagine meglio posizionate per '**{{focus_keyword}}**'. Offre una panoramica di come i concorrenti strutturano i loro contenuti e utilizzano vari elementi per migliorare le prestazioni SEO, evidenziando strategie di successo nelle pagine migliori.""",
    "seo_structure": """In questa sezione, esaminiamo gli elementi tecnici SEO necessari affinché questa pagina funzioni meglio nei motori di ricerca. L'analisi di componenti come il titolo della pagina, la meta descrizione, la gerarchia dei titoli, l'uso delle parole chiave e l'ottimizzazione dei contenuti aiuta i motori di ricerca a comprendere meglio il contenuto della pagina e ne migliora la visibilità nei risultati di ricerca.""",
    "content_analysis": """Questa sezione analizza il contenuto della pagina, inclusi titoli, paragraphi, immagini e altri elementi per determinare quanto bene affronta la parola chiave target e l'argomento. Identifica opportunità di miglioramento nella struttura dei contenuti, nella leggibilità e nell'uso delle parole chiave.""",
    "performance": """Questa sezione fornisce una panoramica delle metriche di prestazione della pagina, inclusi traffico, posizionamenti e coinvolgimento. Identifica tendenze e opportunità di miglioramento basate su dati storici.""",
}

# Dutch translations
NL_TEMPLATE_TEXTS = {
    "overview": """Deze SEO-briefing heeft als doel de online zichtbaarheid van de pagina-URL voor het trefwoord {{focus_keyword}} in de regio {{country}} te verbeteren.

**Focus trefwoord:** {{focus_keyword}}

**Live URL:** {{page_url}}

**Type:** {{page_type}}

**Land:** {{country}}

**Taal:** {{language}}

Momenteel op positie **{{current_rank}}** in **{{country}}** voor het trefwoord **{{focus_keyword}}** in de zoekresultaten in het **{{language}}**.""",
    "keyword_analysis": """Het trefwoord '{{focus_keyword}}' en andere gerelateerde trefwoorden zijn geanalyseerd in vergelijking met de inhoud van de best scorende concurrenten op Google, waarbij is vastgesteld hoe vaak elk trefwoord op hun pagina's is gebruikt, samen met zoekintentie, zoekvolume en trefwoordmoeilijkheid voor elk trefwoord.""",
    "competitor_analysis": """Dit gedeelte biedt een vergelijkende analyse van de best scorende pagina's voor '**{{focus_keyword}}**'. Het geeft een overzicht van hoe concurrenten hun inhoud structureren en verschillende elementen gebruiken om SEO-prestaties te verbeteren, waarbij succesvolle strategieën op de toppagina's worden belicht.""",
    "seo_structure": """In dit gedeelte onderzoeken we de technische SEO-elementen die nodig zijn om deze pagina beter te laten presteren in zoekmachines. Het analyseren van componenten zoals paginatitel, meta-beschrijving, koppenstructuur, trefwoordgebruik en contentoptimalisatie helpt zoekmachines de inhoud van de pagina beter te begrijpen en verbetert de zichtbaarheid ervan in zoekresultaten.""",
    "content_analysis": """Dit gedeelte analyseert de inhoud van de pagina, inclusief koppen, alinea's, afbeeldingen en andere elementen om te bepalen hoe goed deze het doeltrefwoord en onderwerp behandelt. Het identificeert mogelijkheden voor verbetering in contentstructuur, leesbaarheid en trefwoordgebruik.""",
    "performance": """Dit gedeelte geeft een overzicht van de prestatiemetrieken van de pagina, inclusief verkeer, rankings en betrokkenheid. Het identificeert trends en verbetermogelijkheden op basis van historische gegevens.""",
}

# Polish translations
PL_TEMPLATE_TEXTS = {
    "overview": """Ten briefing SEO ma na celu poprawę widoczności online adresu URL strony dla słowa kluczowego {{focus_keyword}} w regionie {{country}}.

**Główne słowo kluczowe:** {{focus_keyword}}

**Aktywny URL:** {{page_url}}

**Typ:** {{page_type}}

**Kraj:** {{country}}

**Język:** {{language}}

Obecnie na pozycji **{{current_rank}}** w **{{country}}** dla słowa kluczowego **{{focus_keyword}}** w wynikach wyszukiwania w języku **{{language}}**.""",
    "keyword_analysis": """Słowo kluczowe '{{focus_keyword}}' i inne powiązane słowa kluczowe zostały przeanalizowane w porównaniu z zawartością najlepiej pozycjonowanych konkurentów w Google, identyfikując, ile razy każde słowo kluczowe zostało użyte na ich stronach, wraz z intencją wyszukiwania, objętością wyszukiwania i trudnością słowa kluczowego dla każdego słowa kluczowego.""",
    "competitor_analysis": """Ta sekcja zawiera analizę porównawczą najlepiej pozycjonowanych stron dla '**{{focus_keyword}}**'. Oferuje przegląd tego, jak konkurenci strukturyzują swoją treść i wykorzystują różne elementy do poprawy wydajności SEO, podkreślając skuteczne strategie na najlepszych stronach.""",
    "seo_structure": """W tej sekcji badamy techniczne elementy SEO niezbędne do tego, aby ta strona lepiej działała w wyszukiwarkach. Analiza komponentów takich jak tytuł strony, meta opis, hierarchia nagłówków, użycie słów kluczowych i optymalizacja treści pomaga wyszukiwarkom lepiej zrozumieć zawartość strony i zwiększa jej widoczność w wynikach wyszukiwania.""",
    "content_analysis": """Ta sekcja analizuje zawartość strony, w tym nagłówki, akapity, obrazy i inne elementy, aby określić, jak dobrze odnosi się do docelowego słowa kluczowego i tematu. Identyfikuje możliwości poprawy struktury treści, czytelności i użycia słów kluczowych.""",
    "performance": """Ta sekcja zawiera przegląd metryk wydajności strony, w tym ruchu, pozycji i zaangażowania. Identyfikuje trendy i możliwości poprawy na podstawie danych historycznych.""",
}


class TemplateData(TypedDict):
    section_type: str
    default_text: str
    language: LanguageEnum


# Create templates for all languages
DEFAULT_TEMPLATES: list[TemplateData] = []

# Map language enum to template texts
LANGUAGE_TEMPLATES = {
    LanguageEnum.EN: TEMPLATE_TEXTS,
    LanguageEnum.DE: DE_TEMPLATE_TEXTS,
    LanguageEnum.CS: CS_TEMPLATE_TEXTS,
    LanguageEnum.FR: FR_TEMPLATE_TEXTS,
    LanguageEnum.ES: ES_TEMPLATE_TEXTS,
    LanguageEnum.IT: IT_TEMPLATE_TEXTS,
    LanguageEnum.NL: NL_TEMPLATE_TEXTS,
    LanguageEnum.PL: PL_TEMPLATE_TEXTS,
}

# Generate templates for all languages and section types
for language, templates in LANGUAGE_TEMPLATES.items():
    for section_type, default_text in templates.items():
        DEFAULT_TEMPLATES.append(
            {
                "section_type": section_type,
                "default_text": default_text,
                "language": language,
            }
        )


async def create_section_templates(db: AsyncSession):
    """Create default section templates if they don't exist."""
    print(f"Creating {len(DEFAULT_TEMPLATES)} section templates...")

    # First, delete all existing templates
    try:
        delete_stmt = delete(SectionTemplate)
        await db.execute(delete_stmt)
        print("Deleted all existing templates")
    except Exception as e:
        print(f"Error deleting existing templates: {str(e)}")

    # Then create new templates
    for template_data in DEFAULT_TEMPLATES:
        try:
            # Create new template
            template = SectionTemplate(**template_data)
            db.add(template)
            print(f"Created template: {template_data['section_type']} - {template_data['language'].value}")
        except Exception as e:
            print(
                f"Error processing template {template_data['section_type']} - {template_data['language'].value}: {str(e)}"
            )

    await db.commit()
    print("Section templates initialization completed.")


async def main():
    """Main function to run the initialization script."""
    print("Initializing default section templates...")
    try:
        async with async_session() as session:
            await create_section_templates(session)
    except Exception as e:
        print(f"Error initializing section templates: {str(e)}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
