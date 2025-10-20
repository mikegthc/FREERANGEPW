export interface DocumentMetadata {
  tasks: {
    content_analysis: {
      completed: boolean
      completed_at: string
    }
  }
  completed_at: string
  processing_type: string
  process_progress: number
  ai_insights_status: string
  force_reprocessing: boolean
  semrush_data_stats: {
    failed: number
    status: string
    successful: number
    total_keywords: number
  }
  task_graph_results: {
    ai_insights: {
      errors: any[]
      status: string
      total_tasks: number
      completed_tasks: number
      competitor_insights: {
        status: string
        results: Record<
          string,
          {
            result: string
            status: string
            competitor_id: number
          }
        >
      }
      performance_insights: {
        result: string
        status: string
      }
      tracked_page_insights: {
        status: string
        results: Record<
          string,
          {
            result: string
            status: string
            tracked_page_id: number
          }
        >
      }
    }
    serp_search: string
    semrush_data: {
      total: number
      failed: number
      status: string
      message: string
      successful: number
    }
    tracked_pages: Record<string, string>
    attach_sections: string
    content_analysis: {
      status: string
      tracked_urls: string[]
      competitor_urls: string[]
      completion_time: string
      tracked_pages_analyzed: number
      competitor_pages_analyzed: number
    }
    page_performance: string
    keyword_placement: {
      errors: any[]
      status: string
      message: string
      total_tasks: number
      tasks_completed: number
      placements_created: number
    }
    keyword_extraction: {
      status: string
      keywords_processed: number
      competitors_processed: number
      tracked_pages_processed: number
    }
    competitor_scraping: {
      stats: {
        total: number
        failed: number
        skipped: number
        completed: number
      }
      status: string
      results: Record<
        string,
        {
          result: {
            status: string
            message: string
            snapshot_id: number
            competitor_id: number
          }
          status: string
          competitor_id: number
        }
      >
      brief_id: number
    }
  }
  ai_insights_message: string
  ai_insights_summary: {
    competitors: number
    performance: string
    completed_at: string
    tracked_pages: number
  }
  processing_progress: {
    tasks: Record<
      string,
      {
        name: string
        result: string
        status: string
        duration: string
        end_time: string
        progress: number
        completed: boolean
        context_id: string
        created_at: string
        start_time: string
        updated_at: string
      }
    >
    status: string
    progress: number
    started_at: string
    updated_at: string
    completed_at: string
    current_task: string
  }
  serp_search_results: {
    status: string
    brief_id: number
  }
  process_completed_at: string
  processing_started_at: string
  competitor_usage_stats: {
    total_keywords: number
    processed_keywords: number
    successful_updates: number
  }
  process_completed_with: string
  competitor_usage_status: string
  ai_insights_completed_at: string
  content_analysis_results: {
    completed_at: string
    tracked_pages_analyzed: number
    competitor_pages_analyzed: number
  }
  keyword_extraction_stats: {
    total_jobs: number
    competitors_processed: number
    tracked_pages_processed: number
  }
  keyword_placement_status: string
  serp_search_completed_at: string
  competitor_insights_stats: {
    total: number
    failed: number
    skipped: number
    completed: number
  }
  competitor_scraping_stats: {
    total: number
    failed: number
    skipped: number
    completed: number
  }
  keyword_extraction_status: string
  keyword_placement_message: string
  performance_metrics_count: number
  semrush_data_completed_at: string
  tracked_page_insights_stats: {
    total: number
    failed: number
    skipped: number
    completed: number
  }
  competitor_usage_completed_at: string
  tracked_page_processing_count: number
  keyword_placement_completed_at: string
  performance_metrics_updated_at: string
  keyword_embeddings_completed_at: string
  keyword_extraction_completed_at: string
  tracked_page_processing_results: Record<string, string>
  competitor_insights_completed_at: string
  competitor_scraping_completed_at: string
  tracked_page_insights_completed_at: string
  tracked_page_processing_completed_at: string
  default_keyword_scoring_weights: number[]
  keyword_scoring_weights: number[]
}

export interface Scoring {
  defaultScoring: number[]
  scoring: number[]
}
