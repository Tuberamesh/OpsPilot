import { useEffect, useRef, useState, type ChangeEvent, type DragEvent, type FormEvent } from 'react'
import { BookOpenText, FileText, Search, Trash2, UploadCloud } from 'lucide-react'
import { getApiErrorMessage } from '../api/errors'
import { useAuth } from '../auth/useAuth'
import {
  deleteKnowledgeDocument,
  fetchKnowledgeDocuments,
  searchKnowledge,
  uploadKnowledgeDocument,
} from '../api/knowledge'
import type {
  KnowledgeDocument,
  KnowledgeSearchResult,
  PaginatedDocuments,
} from '../api/types'
import { EmptyState, ErrorState, LoadingState } from '../components/Feedback'
import { SectionHeading } from '../components/SectionHeading'
import { StatusBadge } from '../components/StatusBadge'
import { formatDate } from '../utils/date'

const emptyDocuments: PaginatedDocuments = {
  items: [],
  total: 0,
  page: 1,
  page_size: 100,
  pages: 0,
}

const allowedExtensions = new Set(['.pdf', '.txt', '.md'])

export function KnowledgeBasePage() {
  const { user } = useAuth()
  const canManageDocuments = user?.role === 'admin' || user?.role === 'engineer'
  const fileInput = useRef<HTMLInputElement>(null)
  const [documents, setDocuments] = useState(emptyDocuments)
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState<number | null>(null)
  const [searchText, setSearchText] = useState('')
  const [results, setResults] = useState<KnowledgeSearchResult[] | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [pendingDelete, setPendingDelete] = useState<KnowledgeDocument | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let active = true
    fetchKnowledgeDocuments()
      .then((response) => {
        if (active) {
          setDocuments(response)
          setError(null)
        }
      })
      .catch((loadError: unknown) => {
        if (active) setError(getApiErrorMessage(loadError, 'Could not load documents.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [reloadKey])

  function chooseFile(file: File | undefined) {
    if (!file) return
    const extension = `.${file.name.split('.').pop()?.toLowerCase() ?? ''}`
    if (!allowedExtensions.has(extension)) {
      setActionError('Choose a PDF, TXT, or Markdown file.')
      setSelectedFile(null)
      return
    }
    setActionError(null)
    setNotice(null)
    setSelectedFile(file)
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    chooseFile(event.target.files?.[0])
  }

  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault()
    setDragging(false)
    chooseFile(event.dataTransfer.files[0])
  }

  async function handleUpload() {
    if (!selectedFile) return
    setUploading(true)
    setUploadProgress(null)
    setActionError(null)
    setNotice(null)
    try {
      const document = await uploadKnowledgeDocument(selectedFile, (progress) => {
        if (progress.total) {
          setUploadProgress(Math.round((progress.loaded / progress.total) * 100))
        }
      })
      setNotice(
        document.status === 'indexed'
          ? `${document.original_filename} was indexed into ${document.chunk_count} chunks.`
          : `${document.original_filename} was received, but processing failed: ${document.processing_error ?? 'No text could be indexed.'}`,
      )
      setSelectedFile(null)
      if (fileInput.current) fileInput.current.value = ''
      setLoading(true)
      setReloadKey((key) => key + 1)
    } catch (uploadError: unknown) {
      setActionError(getApiErrorMessage(uploadError, 'Could not upload this document.'))
    } finally {
      setUploading(false)
      setUploadProgress(null)
    }
  }

  async function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const query = searchText.trim()
    if (query.length < 3) {
      setActionError('Enter at least 3 characters to search the knowledge base.')
      return
    }
    setActionError(null)
    setResults(null)
    setNotice(null)
    try {
      const response = await searchKnowledge(query)
      setResults(response.results)
    } catch (searchError: unknown) {
      setActionError(getApiErrorMessage(searchError, 'Knowledge search failed.'))
    }
  }

  async function confirmDelete() {
    if (!pendingDelete) return
    setActionError(null)
    setNotice(null)
    try {
      const response = await deleteKnowledgeDocument(pendingDelete.id)
      setNotice(
        response.storage_cleanup_warning ??
          `${pendingDelete.original_filename} was deleted.`,
      )
      setPendingDelete(null)
      setLoading(true)
      setReloadKey((key) => key + 1)
      setResults(null)
    } catch (deleteError: unknown) {
      setActionError(getApiErrorMessage(deleteError, 'Could not delete this document.'))
    }
  }

  function retryDocuments() {
    setError(null)
    setReloadKey((key) => key + 1)
  }

  return (
    <div className="page-stack">
      <SectionHeading
        eyebrow="KNOWLEDGE"
        title="Knowledge Base"
        description={canManageDocuments
          ? 'Upload technical documents and search your indexed content.'
          : 'Search and read your permitted technical documents.'}
      />

      {canManageDocuments && (
      <section className="knowledge-panel" aria-labelledby="knowledge-upload-heading">
        <div className="panel-heading">
          <div>
            <h2 id="knowledge-upload-heading">Add a document</h2>
            <p>Supported formats: PDF, TXT, and Markdown</p>
          </div>
          <UploadCloud size={19} aria-hidden="true" />
        </div>
        <label
          className={`knowledge-dropzone${dragging ? ' knowledge-dropzone--active' : ''}`}
          htmlFor="knowledge-file"
          onDragOver={(event) => {
            event.preventDefault()
            setDragging(true)
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
        >
          <input
            ref={fileInput}
            id="knowledge-file"
            className="sr-only"
            type="file"
            accept=".pdf,.txt,.md,application/pdf,text/plain,text/markdown"
            aria-label="Select a document"
            onChange={handleFileChange}
          />
          <FileText size={23} aria-hidden="true" />
          <strong>{selectedFile?.name ?? 'Drop a file here or browse'}</strong>
          <span>Files are parsed and indexed locally for semantic search.</span>
        </label>
        <div className="knowledge-upload-actions">
          {selectedFile && (
            <span className="knowledge-file-size">{formatBytes(selectedFile.size)}</span>
          )}
          <button
            className="button button--primary"
            type="button"
            disabled={!selectedFile || uploading}
            onClick={handleUpload}
          >
            {uploading ? 'Uploading…' : 'Upload document'}
          </button>
        </div>
        {uploading && (
          <div className="knowledge-progress" role="status" aria-live="polite">
            {uploadProgress === null
              ? 'Sending document to the API…'
              : uploadProgress < 100
                ? `Uploading document: ${uploadProgress}%`
                : 'Upload transferred; waiting for indexing result…'}
          </div>
        )}
      </section>
      )}

      {actionError && (
        <div className="knowledge-message knowledge-message--error" role="alert">
          {actionError}
        </div>
      )}
      {notice && (
        <div className="knowledge-message" role="status">
          {notice}
        </div>
      )}

      <section className="knowledge-panel" aria-labelledby="knowledge-search-heading">
        <div className="panel-heading">
          <div>
            <h2 id="knowledge-search-heading">Search documents</h2>
            <p>Search uses the same local embedding model used during indexing.</p>
          </div>
          <Search size={18} aria-hidden="true" />
        </div>
        <form className="knowledge-search-form" onSubmit={handleSearch}>
          <label className="sr-only" htmlFor="knowledge-query">
            Search technical documents
          </label>
          <input
            id="knowledge-query"
            value={searchText}
            minLength={3}
            maxLength={2000}
            placeholder="Ask about an operational issue…"
            onChange={(event) => setSearchText(event.target.value)}
          />
          <button className="button button--secondary" type="submit">
            Search
          </button>
        </form>
        {results && (
          <div className="knowledge-results" aria-live="polite">
            {results.length === 0 ? (
              <EmptyState
                title="No relevant passages found"
                description="Try different terms or upload more technical documentation."
              />
            ) : (
              results.map((result) => (
                <article className="knowledge-result" key={result.chunk_id}>
                  <div className="knowledge-result__source">
                    <BookOpenText size={15} aria-hidden="true" />
                    <strong>{result.document_name}</strong>
                    {result.section && <span>· {result.section}</span>}
                    {result.page_number && <span>· Page {result.page_number}</span>}
                    <span className="knowledge-result__score">
                      Similarity {result.score.toFixed(3)}
                    </span>
                  </div>
                  <p>{result.text}</p>
                </article>
              ))
            )}
          </div>
        )}
      </section>

      <section className="knowledge-panel" aria-labelledby="knowledge-documents-heading">
        <div className="panel-heading">
          <div>
            <h2 id="knowledge-documents-heading">Documents</h2>
            <p>{documents.total} document{documents.total === 1 ? '' : 's'} in the knowledge base</p>
          </div>
        </div>
        {loading && <LoadingState label="Loading knowledge documents" />}
        {error && <ErrorState message={error} onRetry={retryDocuments} />}
        {!loading && !error && documents.items.length === 0 && (
          <EmptyState
            title="No documents uploaded"
            description="Add a PDF, text file, or Markdown runbook to start building your knowledge base."
          />
        )}
        {!loading && !error && documents.items.length > 0 && (
          <div className="table-scroll">
            <table className="data-table knowledge-table">
              <thead>
                <tr>
                  <th scope="col">Document</th>
                  <th scope="col">Status</th>
                  <th scope="col">Chunks</th>
                  <th scope="col">Uploaded</th>
                  {canManageDocuments && <th scope="col"><span className="sr-only">Actions</span></th>}
                </tr>
              </thead>
              <tbody>
                {documents.items.map((document) => (
                  <tr key={document.id}>
                    {canManageDocuments && <td>
                      <div className="knowledge-document-name">{document.original_filename}</div>
                      <div className="knowledge-document-meta">
                        {document.file_extension.toUpperCase()} · {formatBytes(document.size_bytes)}
                      </div>
                      {document.processing_error && (
                        <div className="knowledge-document-error">{document.processing_error}</div>
                      )}
                    </td>}
                    <td><StatusBadge value={document.status} /></td>
                    <td>{document.chunk_count}</td>
                    <td>{formatDate(document.created_at)}</td>
                    <td>
                      {pendingDelete?.id === document.id ? (
                        <div className="knowledge-delete-confirm" role="alertdialog">
                          <span>Delete this document?</span>
                          <button
                            className="text-button"
                            type="button"
                            onClick={confirmDelete}
                          >
                            Confirm
                          </button>
                          <button
                            className="text-button"
                            type="button"
                            onClick={() => setPendingDelete(null)}
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <button
                          className="knowledge-delete-button"
                          type="button"
                          aria-label={`Delete ${document.original_filename}`}
                          onClick={() => setPendingDelete(document)}
                        >
                          <Trash2 size={15} aria-hidden="true" />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}
