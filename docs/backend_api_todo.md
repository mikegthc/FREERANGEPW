Below is a high-level API specification for **all endpoints** that the Nuxt frontend expects from the backend. Each section shows the route, the HTTP method, a description, and details of the request/response payloads. These APIs are called in various places throughout the Nuxt app (the `server/api/**` files in the codebase). 

Most requests expect an **Authorization** token (stored in `auth_token` cookie) or a Bearer token in the header. Some endpoints also allow or require additional headers like `Content-Type: application/json`.

---

## 1. Authentication

### **POST /api/login**

- **Purpose**: Log a user in; returns an access token on success.
- **Expects**:
  - `Content-Type: application/x-www-form-urlencoded`
  - Body (Form data):
    ```ts
    {
      "email": string,
      "password": string
    }
    ```
- **Returns** (on success):
  ```ts
  {
    "access_token": string
  }
  ```
- **Behavior**:
  - On success, the frontend stores `access_token` in a cookie named `auth_token`.
  - If invalid credentials, the endpoint responds with an error and status code (e.g., 401 or 403).

---

## 2. Documents Collection

### **GET /api/documents**

- **Purpose**: Fetch a list of all documents (pages) the user has created or can see.
- **Authentication**: Required (`auth_token` cookie or Bearer token).
- **Returns**: An array of document objects:
  ```ts
  interface Document {
    id: string;                // Document ID
    name?: string;            // Optional user-defined title (may be missing)
    url: string;              // The page URL to be optimized
    keyword: string;          // Focus keyword
    page_type: string;        // e.g. "product", "blog", "advisory"
    country: string;          // e.g. "de", "au", etc.
    language: string;         // e.g. "de", "en", etc.
    creation_date?: string;   // String date when it was created
    // ...plus possibly other fields like "deleted_at", etc.
  }
  ```

### **POST /api/documents**

- **Purpose**: Create a new document (page) for SEO analysis.
- **Authentication**: Required.
- **Body**: 
  ```ts
  {
    url: string,      // Required, min length 2, valid URL format
    name?: string,    // Optional document name
    keyword: string,  // e.g. "E-Auto Versicherung"
    page_type: "product" | "blog" | "advisory",
    country: "de" | "au" | "cz" | "ie" | "ch",   // Example set
    language: "de" | "en" | "cs"
  }
  ```
- **Returns**:
  ```ts
  {
    id: string;  // Newly created document ID
  }
  ```
- **Behavior**:
  - On success, the frontend fetches documents again to refresh the list.
  - Returns an error (e.g., 400 or 422) if validation fails.

---

## 3. Single Document Endpoints

### **GET /api/documents/[id]**

- **Purpose**: Retrieve details for one specific document by its ID.
- **Authentication**: Required.
- **Parameters**:
  - `id`: string — the document’s unique ID.
- **Returns**:
  ```ts
  {
    id: string,
    url: string,
    name?: string,
    keyword: string,
    page_type: string,
    country: string,
    language: string,
    // Possibly other metadata, e.g. ranking, created_at, etc.
  }
  ```

### **DELETE /api/documents/[id]**

- **Purpose**: Permanently remove a document from the database.
- **Authentication**: Required.
- **Parameters**:
  - `id`: string — the document’s unique ID.
- **Returns** (on success):
  ```ts
  {
    "message": "success"
  }
  ```
- **Behavior**:
  - The document is marked deleted or removed outright.
  - Returns an error (e.g., 404) if the document doesn’t exist.

---

## 4. Document “Overview” Analysis

### **GET /api/documents/[id]/overview**

- **Purpose**: Fetch the “Overview” analysis of a document (e.g., ranking, or a short summary).
- **Authentication**: Required.
- **Parameters**:
  - `id`: string (Document ID)
- **Returns**: 
  ```ts
  interface DocumentOverview {
    section_text: string;  // The main text content for "Overview" section
    display: boolean;      // Whether it's visible/active in the UI
    ranking?: number;      // Possibly the document’s ranking or status
    // Could have extra fields if the backend includes them
  }
  ```
- **Errors**:
  - Returns an error if the user doesn’t have access or the document doesn’t exist.

---

## 5. Document “Performance” Analysis

### **GET /api/documents/[id]/performance**

- **Purpose**: Get the SEO performance metrics for the given document (search console data, clicks, etc.).
- **Authentication**: Required.
- **Parameters**:
  - `id`: string (Document ID)
- **Returns**:
  ```ts
  interface DocumentPerformance {
    section_text: string;  // Additional text for the "Performance" section
    display: boolean;      // Whether the section is visible
    metrics: {
      month: string;        // e.g. "January 2024"
      clicks: number;
      impressions: number;
      ctr: string;          // e.g. "2.3%"
      avg_positions: string; 
    }[];
    insights: string;      // Possibly markdown text with performance tips
  }
  ```
- **Behavior**:
  - If the user or the backend has no data, can return an empty metrics array or an error.

---

## 6. Document “Keyword Analysis”

### **GET /api/documents/[id]/keyword_analysis**

- **Purpose**: Get details of AI keyword suggestions, difficulty, volumes, etc.
- **Authentication**: Required.
- **Parameters**:
  - `id`: string (Document ID)
- **Returns**:
  ```ts
  interface DocumentKeywordAnalysis {
    section_text: string;  // The text for the "Keyword Analysis" section
    display: boolean;      // Visible or hidden
    keyword_number_1?: boolean; // Flag if the doc is already at top ranking
    keyword_suggestions: {
      competitors: Competitor[];  // competitor list used in table columns
      data: KeywordData[];        // array of keywords
    };
    keyword_placement_suggestions: {
      heading_id: number;
      type: string;     // e.g. "H2"
      text: string;     // heading text
      suggestions: {
        suggestion: string;
        number: number;     // e.g. search volume or some numeric metric
        keyword_id: number; // reference ID
        manual: boolean;    // was it manually added or auto
        placement_id: number;
      }[];
    }[];
  }

  // For reference:
  interface Competitor {
    name: string;
    url: string;
    position: number;
    // ...
  }

  interface KeywordData {
    id: number;
    document_id: number;
    keyword: string;
    volume: number;
    kd: number;         // "keyword difficulty" percent
    score: number;      // internal "priority" or "useful" metric
    suggested: boolean; // user manually set or AI recommended
    ai_suggested: boolean;
    intents: string[];  // e.g. ["I","C","N","T"]
    values: number[];   // usage across competitor columns
  }
  ```
- **Behavior**:
  - If `keyword_number_1 = true`, the frontend typically won't show competitor or keyword suggestions.

---

## 7. Document “Competitor Analysis”

### **GET /api/documents/[id]/competitor_analysis**

- **Purpose**: Fetch competitor pages that rank for the same or related keyword, including headings, word count, etc.
- **Authentication**: Required.
- **Parameters**:
  - `id`: string (Document ID)
- **Returns**:
  ```ts
  interface DocumenCompetitorAnalysis {
    section_text: string;
    display: boolean;
    keyword_number_1?: boolean; // same usage as in keyword analysis
    competitors: Competitor[];
  }

  interface Competitor {
    id: string;
    name: string;
    url: string;
    position: number;
    page_type?: string;
    heading_structure?: string;  // markdown or similar
    key_findings: string;        // markdown summary
    faqs: string;                // competitor page FAQ in markdown
    word_count: number;
    images: string;             // markdown or data about images
    tables: string;             // markdown or table info
    internal_links: number;
    external_links: number;
    cta_position: string;       // markdown / text
    meta_description: string;
    title: string;
    // ...any other metadata fields
  }
  ```
- **Behavior**:
  - The frontend displays each competitor in an “accordion” or “grid”.

---

## 8. Document “SEO Structure”

### **GET /api/documents/[id]/seo_structure**

- **Purpose**: Return headings, indexability flags, meta tags, social/OG tags, images, internal/external links, etc.
- **Authentication**: Required.
- **Parameters**:
  - `id`: string (Document ID)
- **Returns**:
  ```ts
  interface DocumentSEOStructure {
    display: boolean;
    section_text: string;
    headlines: { type: string; text: string }[];
    wc: number;
    social: {
      og_title: string;
      og_description: string;
      og_type: string;
      og_image: string;
      og_url: string;
      og_site_name: string;
      // ...
    };
    indexability: {
      canonical_url: string;
      robots_txt: string;
      robots_meta_tag: string;
      x_robots_tag: string;
      sitemaps: string[];
      sitemap_check: boolean; // possibly present
      published_date: string; // optional
      modified_date: string;  // optional
    };
    meta: {
      title: string;
      description: string;
    };
    cta: number;
    images: {
      alt: string;
      title: string | null;
      url: string;
    }[];
    infographics: { image_url: string }[];
    external_links: { text: string; url: string; type: string }[];
    internal_links: { text: string; url: string; type: string }[];
    links: { text: string; url: string; type: string }[];
  }
  ```
- **Behavior**:
  - The frontend shows them in an accordion by subcategories: meta, headlines, indexability, social, images, links, etc.

---

## 9. Document “Content Analysis”

### **GET /api/documents/[id]/content_analysis**

- **Purpose**: (Not always used) Provides AI-driven content analysis, FAQ gap, etc.
- **Authentication**: Required.
- **Parameters**:
  - `id`: string
- **Returns** (example shape):
  ```ts
  interface DocumentContentAnalysis {
    section_text: string;
    display: boolean;
    format_analysis: string;  // markdown
    faq_gap_analysis: {
      text: string;
      faq_coverage: {
        competitors: string[];
        coverage: {
          text: string;
          results: ("detailed" | "partially" | "no")[];
        }[];
      };
      suggestions: string; // markdown
      gaps: string;        // markdown
    };
    // ...
  }
  ```
- **Behavior**:
  - Might be omitted if the document is already #1 or the backend does not generate content analysis.

---

## 10. Updating Document Section Text

### **PUT /api/documents/[id]/section_text**

- **Purpose**: Update the markdown text of a specific section. Example sections: `"overview"`, `"competitor_analysis"`, etc.
- **Authentication**: Required.
- **Parameters**:
  - `id`: string (Document ID)
- **Body**:
  ```ts
  {
    text: string;     // The new markdown text
    section: string;  // e.g. "overview", "keyword_analysis", etc.
  }
  ```
- **Returns**:
  ```ts
  {
    id: string;  // Document id
    // Possibly the updated text or section
  }
  ```
- **Behavior**:
  - On success, the user sees the updated section text.

---

## 11. Updating Document Section Visibility

### **PUT /api/documents/[id]/section_display**

- **Purpose**: Toggle a document’s section’s visibility in the final PDF or preview.
- **Authentication**: Required.
- **Parameters**:
  - `id`: string
- **Body**:
  ```ts
  {
    status: boolean;  // true => show, false => hide
    section: string;  // "overview", "performance", etc.
  }
  ```
- **Returns**:
  ```ts
  {
    id: string;  // Document id
    // Possibly other metadata
  }
  ```

---

## 12. Recalculate Placements

### **PUT /api/documents/[id]/recalculate_placements**

- **Purpose**: Triggers re-computation of AI keyword placement suggestions for headings, after user changes some suggestions.
- **Authentication**: Required.
- **Parameters**:
  - `id`: string
- **Returns**:
  ```ts
  // Typically returns updated data of
  // 'keyword_placement_suggestions' array, same shape as GET /keyword_analysis
  [
    {
      heading_id: number,
      text: string,
      type: string,
      suggestions: [...]
    },
    ...
  ]
  ```
- **Behavior**:
  - The client calls this whenever it wants to refresh keyword placements from the backend.

---

## 13. Managing Keyword Suggestions

### **PUT /api/keywords/[id]**

- **Purpose**: Update a keyword object’s status (e.g. `suggested = true`/`false`).
- **Authentication**: Potentially required or handled similarly.
- **Parameters**:
  - `id`: string or number (the unique ID of the keyword).
- **Body**:
  ```ts
  {
    suggested: boolean;
    // possibly other fields
  }
  ```
- **Returns**: Typically a 200 or error.

---

## 14. Adding a Keyword Placement

### **POST /api/documents/[id]/keyword_placements**

- **Purpose**: Create or attach a “placement” entry to a heading to say “this keyword goes here” (manually or AI).
- **Authentication**: Required.
- **Parameters**:
  - `id`: string (Document ID)
- **Body**:
  ```ts
  {
    "heading_id": number,      // The target heading
    "keyword_data_id": number, // The ID of the keyword to place
    "manual": boolean,         // true if user manually added
    "placement_id": string|number (ignored if creating new)
    "status": boolean = true   // typically set by client
  }
  ```
- **Returns**:
  ```ts
  {
    "placement_id": number; // Or newly created ID
  }
  ```

---

## 15. Deleting a Keyword Placement

### **DELETE /api/documents/keyword_placements/[id]**

- **Purpose**: Remove a specific keyword placement from a heading.
- **Authentication**: Required.
- **Parameters**:
  - `id`: the placement’s unique ID.
- **Returns**: 
  - Typically a 200 response or an error if not found.

---

## 16. Summary of Cookie/Token Usage

- The frontend primarily uses `auth_token` (an **HTTP-only** cookie) to authenticate. Some endpoints will set or require a Bearer token in the `Authorization` header. 
- For each request, the user is required to be logged in (unless the endpoint is for login itself). 
- If `auth_token` is missing or invalid, the backend typically returns 401/403, prompting the user to be redirected to `/login`.

---

## 17. Example Error Handling

Most endpoints can return:

```ts
{
  "statusCode": number,
  "message": string,
  "data"?: any    // optional additional error info
}
```

Examples:
- **400** (Bad Request) if parameters are invalid.
- **401** or **403** (Unauthorized/Forbidden) if auth fails.
- **404** if resource not found (document or keyword).
- **500** (Internal Server Error) for unexpected backend issues.

---

## 18. Minimal Types Reference

Below are some of the core interface references seen in the code. They may differ slightly depending on your backend responses:

```ts
// Document
interface DocumentItem {
  id: number | string;
  url: string;
  name?: string;
  keyword: string;
  page_type: string;  // "product" | "blog" | ...
  country: string;    // "de" | ...
  language: string;   // "en" | "de" | ...
  deleted?: boolean;
  deleted_at?: string | null;
  // ...
}

// DocumentOverview
interface DocumentOverview {
  section_text: string;
  display: boolean;
  ranking?: number;
}

// DocumentPerformance
interface DocumentPerformance {
  section_text: string;
  display: boolean;
  metrics: DocumentPerformanceMetrics[];
  insights: string;
}
interface DocumentPerformanceMetrics {
  month: string;
  clicks: number;
  impressions: number;
  ctr: string;
  avg_positions: string;
}

// DocumentKeywordAnalysis
interface DocumentKeywordAnalysis {
  section_text: string;
  display: boolean;
  keyword_number_1?: boolean;
  keyword_suggestions: KeywordSuggestion;
  keyword_placement_suggestions: KeywordPacementHeading[];
}
interface KeywordSuggestion {
  competitors: Competitor[];
  data: KeywordData[];
}
interface KeywordData {
  id: number;
  document_id: number;
  keyword: string;
  volume: number;
  kd: number;
  score: number;
  suggested: boolean;
  ai_suggested: boolean;
  intents: string[];
  values: number[];
}
interface KeywordPacementHeading {
  heading_id: number;
  text: string;
  type: string; // "H1" | "H2" | ...
  suggestions: KeywordPacementHeadingSuggestion[];
}
interface KeywordPacementHeadingSuggestion {
  suggestion: string;
  number: number;
  keyword_id: number;
  manual: boolean;
  placement_id: number;
}

// DocumentCompetitorAnalysis
interface DocumenCompetitorAnalysis {
  section_text: string;
  display: boolean;
  keyword_number_1?: boolean;
  competitors: Competitor[];
}
interface Competitor {
  id: string;
  name: string;
  url: string;
  position: number;
  word_count: number;
  images: string;
  tables: string;
  meta_description: string;
  heading_structure?: string;
  key_findings: string;
  faqs: string;
  // ...
}

// DocumentSEOStructure
interface DocumentSEOStructure {
  display: boolean;
  section_text: string;
  headlines: SEOStructureHeadline[];
  wc: number;
  social: SEOStructureSocial;
  indexability: SEOStructureIndexability;
  meta: SEOStructureMeta;
  cta: number;
  images: SEOStructureImage[];
  infographics: SEOStructureInfographic[];
  external_links: SEOStructureLink[];
  internal_links: SEOStructureLink[];
  links: SEOStructureLink[];
}
interface SEOStructureHeadline {
  type: string;
  text: string;
}
interface SEOStructureSocial {
  og_title: string;
  og_description: string;
  og_type: string;
  og_image: string;
  og_url: string;
  og_site_name: string;
}
interface SEOStructureIndexability {
  canonical_url: string;
  robots_txt: string;
  robots_meta_tag: string;
  x_robots_tag: string;
  sitemaps: string[];
  // ...
}
interface SEOStructureMeta {
  title: string;
  description: string;
}
interface SEOStructureImage {
  alt: string;
  title: string | null;
  url: string;
}
interface SEOStructureInfographic {
  image_url: string;
}
interface SEOStructureLink {
  text: string;
  url: string;
  type: string;
}
```

---

## Conclusion

These are all the primary routes Nuxt calls. Each corresponds directly to a file in `server/api/**` in the Nuxt codebase. The backend must implement these endpoints (and return data in the specified shapes) for the Nuxt app to function as intended. 

- **Remember**: The actual properties could be more extensive (or slightly different) if the backend returns more fields. The above outlines the core fields observed in the front-end logic.
- **Authentication**: Typically via `auth_token` cookie or `Authorization: Bearer ...`.  
- **Error Handling**: Standard HTTP codes are used (400–500 range).  
- **Data Format**: Generally `application/json`, except `/api/login` expects form-url-encoded credentials.  

By adhering to these endpoints and payload structures, you’ll ensure the Nuxt frontend’s features (Document listing, analysis details, competitor/keyword toggles, etc.) all work properly.