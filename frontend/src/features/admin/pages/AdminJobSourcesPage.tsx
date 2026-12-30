/**
 * Company job boards JobPilot reads jobs from, through each provider's
 * official public API (Greenhouse, Lever, Ashby, Workable, SmartRecruiters,
 * Recruitee). Admins add a board by its name in the board URL, or pick one
 * from a starter list of companies, then watch each board's health, sync on
 * demand, pause or remove it.
 *
 * Adding a board syncs it once straight away, so a typo is caught at once
 * ("board not found") instead of silently producing no jobs.
 */
import { Plus, RefreshCw, Rss } from 'lucide-react'
import { type FormEvent, useCallback, useState } from 'react'
import { Button } from '../../../components/ui/Button'
import tableStyles from '../../../components/ui/DataTable.module.css'
import { Dialog } from '../../../components/ui/Dialog'
import { Alert, Badge, Card, EmptyState, PageHeader, type Tone } from '../../../components/ui/Feedback'
import { SelectField, TextField } from '../../../components/ui/FormField'
import { Spinner } from '../../../components/ui/Spinner'
import { ApiError, describeError } from '../../../lib/api/apiError'
import { formatDateTime } from '../../../lib/formatters'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { type BoardProvider, PROVIDER_LABELS } from '../../jobs/types'
import { type JobSource, type SourceHealth, type SyncResult, adminApi } from '../api/adminApi'
import { JobFeedsCard } from '../components/JobFeedsCard'
import { PopularCompaniesCard } from '../components/PopularCompaniesCard'
import { BOARD_URL_EXAMPLES, type SyncMessage, describeSyncResult, extractBoardToken } from '../jobSourceHelpers'
import styles from './AdminInvitationsPage.module.css'

const HEALTH: Record<SourceHealth, { label: string; tone: Tone }> = {
  HEALTHY: { label: 'Healthy', tone: 'success' },
  FAILING: { label: 'Failing', tone: 'danger' },
  NEVER_SYNCED: { label: 'Not synced yet', tone: 'neutral' },
  DISABLED: { label: 'Paused', tone: 'neutral' },
}

const PROVIDER_OPTIONS = (Object.keys(BOARD_URL_EXAMPLES) as BoardProvider[]).map((value) => ({
  value,
  label: PROVIDER_LABELS[value],
}))

export function AdminJobSourcesPage() {
  const [isAddOpen, setIsAddOpen] = useState(false)
  const [addDialogKey, setAddDialogKey] = useState(0)
  const [sourceToDelete, setSourceToDelete] = useState<JobSource | null>(null)
  const [message, setMessage] = useState<SyncMessage | null>(null)
  const [busySourceId, setBusySourceId] = useState<string | null>(null)
  const [isSyncingAll, setIsSyncingAll] = useState(false)

  const loadSources = useCallback((signal: AbortSignal) => adminApi.listJobSources(signal), [])
  const sources = useApiResource(loadSources)
  const loadSuggestions = useCallback((signal: AbortSignal) => adminApi.listSuggestedJobSources(signal), [])
  const suggestions = useApiResource(loadSuggestions)
  const loadFeeds = useCallback((signal: AbortSignal) => adminApi.listJobFeeds(signal), [])
  const feeds = useApiResource(loadFeeds)

  function reloadAll() {
    sources.reload()
    suggestions.reload()
    feeds.reload()
  }

  function openAddDialog() {
    setAddDialogKey((key) => key + 1)
    setIsAddOpen(true)
  }

  async function runAction(source: JobSource, action: () => Promise<SyncMessage>) {
    setBusySourceId(source.id)
    setMessage(null)
    try {
      setMessage(await action())
    } catch (error) {
      setMessage({ tone: 'danger', text: describeError(error) })
    } finally {
      setBusySourceId(null)
      sources.reload()
    }
  }

  const syncNow = (source: JobSource) =>
    runAction(source, async () => describeSyncResult(await adminApi.syncJobSource(source.id)))

  const toggleEnabled = (source: JobSource) =>
    runAction(source, async () => {
      const updated = await adminApi.updateJobSource(source.id, { is_enabled: !source.is_enabled })
      return {
        tone: 'success',
        text: updated.is_enabled
          ? `${updated.company_name} resumed. It will be included in the next sync.`
          : `${updated.company_name} paused. Its jobs stay listed until they close.`,
      }
    })

  async function syncAll() {
    setIsSyncingAll(true)
    setMessage(null)
    try {
      await adminApi.syncAllJobSources()
      setMessage({
        tone: 'info',
        text: 'Syncing every active board in the background. Refresh in a minute to see the results.',
      })
    } catch (error) {
      setMessage({ tone: 'danger', text: describeError(error) })
    } finally {
      setIsSyncingAll(false)
    }
  }

  const hasEnabledSources = sources.data?.some((source) => source.is_enabled) ?? false

  return (
    <>
      <PageHeader
        title="Job sources"
        description="Company job boards JobPilot reads open roles from, using their official public APIs."
        actions={
          <>
            {hasEnabledSources && (
              <Button variant="secondary" leadingIcon={<RefreshCw />} isLoading={isSyncingAll} onClick={syncAll}>
                Sync all
              </Button>
            )}
            <Button leadingIcon={<Plus />} onClick={openAddDialog}>
              Add job board
            </Button>
          </>
        }
      />
      <Card title="Your job boards">
        {message && <Alert tone={message.tone}>{message.text}</Alert>}
        {sources.errorMessage && (
          <Alert tone="danger" title="Could not load job sources">
            {sources.errorMessage}{' '}
            <Button variant="ghost" size="sm" onClick={sources.reload}>
              Retry
            </Button>
          </Alert>
        )}

        {sources.isLoading && !sources.data ? (
          <div className={tableStyles.loadingRow}>
            <Spinner label="Loading job sources" />
          </div>
        ) : sources.data && sources.data.length === 0 ? (
          <EmptyState
            icon={<Rss />}
            title="No job boards yet"
            description="Add a company's job board, or pick companies from the list below, to start gathering open roles."
            action={<Button onClick={openAddDialog}>Add job board</Button>}
          />
        ) : (
          sources.data && (
            <div className={tableStyles.wrapper}>
              <table className={tableStyles.table}>
                <thead>
                  <tr>
                    <th scope="col">Company</th>
                    <th scope="col">Status</th>
                    <th scope="col">Open jobs</th>
                    <th scope="col">Last successful sync</th>
                    <th scope="col">
                      <span className="visually-hidden">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {sources.data.map((source) => (
                    <tr key={source.id}>
                      <td data-label="Company">
                        <div>
                          <div className={tableStyles.primaryText}>{source.company_name}</div>
                          <div className={tableStyles.secondaryText}>
                            {PROVIDER_LABELS[source.provider]} ·{' '}
                            <a href={source.board_url} target="_blank" rel="noopener noreferrer">
                              {source.board_token}
                            </a>
                          </div>
                        </div>
                      </td>
                      <td data-label="Status">
                        <div>
                          <Badge tone={HEALTH[source.health].tone}>
                            {source.sync.status === 'RUNNING' ? 'Syncing…' : HEALTH[source.health].label}
                          </Badge>
                          {source.health === 'FAILING' && source.sync.last_error && (
                            <div className={tableStyles.secondaryText}>
                              {source.sync.last_error}
                              {source.sync.consecutive_failures > 1 &&
                                ` (failed ${source.sync.consecutive_failures} times in a row)`}
                            </div>
                          )}
                        </div>
                      </td>
                      <td data-label="Open jobs">{source.sync.jobs_active}</td>
                      <td data-label="Last successful sync">{formatDateTime(source.sync.last_success_at)}</td>
                      <td className={tableStyles.actionsCell}>
                        <div className={tableStyles.rowActions}>
                          {source.is_enabled && (
                            <Button
                              variant="secondary"
                              size="sm"
                              isLoading={busySourceId === source.id}
                              disabled={busySourceId !== null && busySourceId !== source.id}
                              onClick={() => syncNow(source)}
                            >
                              Sync now
                            </Button>
                          )}
                          <Button
                            variant="ghost"
                            size="sm"
                            disabled={busySourceId !== null}
                            onClick={() => toggleEnabled(source)}
                          >
                            {source.is_enabled ? 'Pause' : 'Resume'}
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            disabled={busySourceId !== null}
                            onClick={() => setSourceToDelete(source)}
                          >
                            Remove
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        )}
      </Card>
      <p className={styles.pageNote}>
        Jobs are refreshed when you sync, and every day once the daily schedule is set up (see docs/DEPLOYMENT.md).
      </p>

      {feeds.data && feeds.data.length > 0 && (
        <JobFeedsCard feeds={feeds.data} onMessage={setMessage} onChanged={reloadAll} />
      )}
      {suggestions.data && suggestions.data.length > 0 && (
        <PopularCompaniesCard suggestions={suggestions.data} onMessage={setMessage} onChanged={reloadAll} />
      )}

      <AddJobSourceDialog
        key={addDialogKey}
        isOpen={isAddOpen}
        onClose={() => setIsAddOpen(false)}
        onAdded={(result) => {
          setIsAddOpen(false)
          setMessage(describeSyncResult(result))
          reloadAll()
        }}
      />
      <DeleteJobSourceDialog
        source={sourceToDelete}
        onClose={() => setSourceToDelete(null)}
        onDeleted={(deleted) => {
          setSourceToDelete(null)
          setMessage({ tone: 'success', text: `${deleted.company_name} and its jobs were removed.` })
          reloadAll()
        }}
      />
    </>
  )
}

interface AddJobSourceDialogProps {
  isOpen: boolean
  onClose: () => void
  onAdded: (result: SyncResult) => void
}

function AddJobSourceDialog({ isOpen, onClose, onAdded }: AddJobSourceDialogProps) {
  const [provider, setProvider] = useState<BoardProvider>('GREENHOUSE')
  const [boardInput, setBoardInput] = useState('')
  const [companyName, setCompanyName] = useState('')
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [boardError, setBoardError] = useState<string | undefined>()
  const [isSubmitting, setIsSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setIsSubmitting(true)
    setErrorMessage(null)
    setBoardError(undefined)
    try {
      onAdded(
        await adminApi.addJobSource({
          provider,
          board_token: extractBoardToken(boardInput),
          company_name: companyName.trim(),
        }),
      )
    } catch (error) {
      const fieldError = error instanceof ApiError ? error.messageForField('board_token') : undefined
      if (fieldError) setBoardError(fieldError)
      else setErrorMessage(describeError(error))
    } finally {
      setIsSubmitting(false)
    }
  }

  const exampleUrl = BOARD_URL_EXAMPLES[provider]

  return (
    <Dialog
      isOpen={isOpen}
      onClose={onClose}
      title="Add job board"
      description="We check the board and gather its open roles straight away. This can take a few seconds."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="add-job-source-form"
            isLoading={isSubmitting}
            disabled={!boardInput.trim() || !companyName.trim()}
          >
            Add and sync
          </Button>
        </>
      }
    >
      <form id="add-job-source-form" className={styles.stack} onSubmit={handleSubmit}>
        {errorMessage && <Alert tone="danger">{errorMessage}</Alert>}
        <SelectField
          label="Job board provider"
          value={provider}
          onChange={(event) => setProvider(event.target.value as BoardProvider)}
          options={PROVIDER_OPTIONS}
        />
        <TextField
          label="Board name or URL"
          hint={`The company's name in its careers link, like "acme" in ${exampleUrl}, or paste the whole link.`}
          placeholder="acme"
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          required
          maxLength={200}
          value={boardInput}
          error={boardError}
          onChange={(event) => setBoardInput(event.target.value)}
        />
        <TextField
          label="Company name"
          hint="Shown on every job from this board."
          placeholder="Acme Inc."
          required
          maxLength={120}
          value={companyName}
          onChange={(event) => setCompanyName(event.target.value)}
        />
      </form>
    </Dialog>
  )
}

interface DeleteJobSourceDialogProps {
  source: JobSource | null
  onClose: () => void
  onDeleted: (source: JobSource) => void
}

function DeleteJobSourceDialog({ source, onClose, onDeleted }: DeleteJobSourceDialogProps) {
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [isDeleting, setIsDeleting] = useState(false)

  async function confirmDelete() {
    if (!source) return
    setIsDeleting(true)
    setErrorMessage(null)
    try {
      await adminApi.deleteJobSource(source.id)
      onDeleted(source)
    } catch (error) {
      setErrorMessage(describeError(error))
    } finally {
      setIsDeleting(false)
    }
  }

  return (
    <Dialog
      isOpen={source !== null}
      onClose={onClose}
      title="Remove job board"
      description={
        source
          ? `This removes ${source.company_name} and all ${source.sync.jobs_active} of its jobs from JobPilot. You can add the board again later.`
          : undefined
      }
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="danger" isLoading={isDeleting} onClick={confirmDelete}>
            Remove board
          </Button>
        </>
      }
    >
      {errorMessage ? <Alert tone="danger">{errorMessage}</Alert> : <p>To stop syncing but keep its jobs, pause it instead.</p>}
    </Dialog>
  )
}
