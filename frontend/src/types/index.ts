export interface ApiResponse<T> {
  code: number
  message: string
  data: T
}

export interface PageData<T> {
  list: T[]
  total: number
  page: number
  page_size: number
}

export interface PageParams {
  page?: number
  page_size?: number
}

export type TicketStatus = 'pending' | 'processing' | 'resolved' | 'closed'
export type TicketPriority = 'P1' | 'P2' | 'P3' | 'P4'
export type FaultType =
  | '网络故障'
  | '远程接入'
  | '硬件外设'
  | '账号权限'
  | '应用软件'
  | '终端系统'

export interface UserMe {
  id: number
  username: string
  status: boolean
  roles: string[]
  permissions: string[]
}

export interface LoginResult {
  access_token: string
  token_type: string
  expires_in: number
}

export interface Ticket {
  id: number
  ticket_no: string
  title: string
  description: string
  fault_type: FaultType
  priority: TicketPriority
  status: TicketStatus
  creator_id: number
  assignee_id: number | null
  ai_analysis: AnalysisResult | null
  solution: string | null
  is_deleted: boolean
  resolved_at: string | null
  created_at: string
  updated_at: string
}

export interface TicketStatusLog {
  id: number
  from_status: TicketStatus
  to_status: TicketStatus
  operator_id: number
  created_at: string
}

export interface TicketDetail extends Ticket {
  status_logs: TicketStatusLog[]
}

export interface TicketListParams extends PageParams {
  status?: TicketStatus
  fault_type?: FaultType
  priority?: TicketPriority
  keyword?: string
  assignee_id?: number
  creator_id?: number
}

export interface TicketCreatePayload {
  title: string
  description: string
  fault_type: FaultType
  priority: TicketPriority
}

export interface TicketUpdatePayload {
  title?: string
  description?: string
  fault_type?: FaultType
  priority?: TicketPriority
  assignee_id?: number | null
}

export interface AnalysisSource {
  type?: string
  document_id?: number | null
  ticket_id?: number | null
  ticket_no?: string | null
  chunk_id?: string | number | null
  title?: string | null
  source?: string | null
  score?: number | null
  [key: string]: unknown
}

export interface AnalysisResult {
  fault_type?: string
  priority_suggestion?: string
  possible_causes?: string[]
  analysis?: string
  steps?: string[]
  sources?: AnalysisSource[]
  degraded?: boolean
  warnings?: unknown[]
}

export type TaskStatus = 'pending' | 'running' | 'done' | 'failed'

export interface AnalysisStart {
  task_id: string
  status: TaskStatus
}

export interface AnalysisTask {
  task_id: string
  status: TaskStatus
  ticket_id?: number | null
  result?: AnalysisResult | null
  error_code?: number | null
  error?: string | null
  attempts?: number | null
  created_at?: string | null
  updated_at?: string | null
}

export type VectorStatus =
  | 'pending'
  | 'indexing'
  | 'indexed'
  | 'failed'
  | 'reindexing'
  | 'deleting'

export interface KnowledgeDocument {
  id: number
  title: string
  category: FaultType
  source_type: 'text' | 'md' | 'txt' | 'pdf'
  source_path: string | null
  source: string | null
  version: string | null
  author: string | null
  content_hash: string
  chunk_count: number
  vector_status: VectorStatus
  vector_error: string | null
  created_at: string
  updated_at: string
}

export interface KnowledgeListParams extends PageParams {
  category?: FaultType
  keyword?: string
}

export interface KnowledgeTextPayload {
  title: string
  category: FaultType
  content: string
  source?: string
  version?: string
  author?: string
}

export interface KnowledgeFilePayload {
  title: string
  category: FaultType
  file: File
  source?: string
  version?: string
  author?: string
}

export interface Conversation {
  id: number
  user_id: number
  title: string | null
  ticket_id: number | null
  created_at: string
  updated_at: string
}

export interface ToolCallRecord {
  id?: string
  name?: string
  args?: Record<string, unknown>
  round?: number
  type?: string
  [key: string]: unknown
}

export interface ToolResultRecord {
  id?: string
  name?: string
  ok?: boolean
  count?: number
  elapsed_ms?: number
  error_code?: number | null
  message?: string | null
  preview?: string | null
  truncated?: boolean
  [key: string]: unknown
}

export interface ChatMessageRecord {
  id: number
  conversation_id: number
  role: 'user' | 'assistant' | 'tool'
  content: string
  status: 'completed' | 'failed' | 'partial'
  error_code: number | null
  error_message: string | null
  tool_calls_json: ToolCallRecord[] | null
  tool_results_json: ToolResultRecord[] | null
  sources_json: AnalysisSource[] | null
  token_count: number | null
  model_name: string | null
  latency_ms: number | null
  created_at: string
}

export interface ChatWarning {
  code: number
  message?: string
}
