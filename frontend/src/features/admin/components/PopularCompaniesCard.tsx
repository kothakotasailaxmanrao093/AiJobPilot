/**
 * Starter list of companies with working public job boards. Add one at a
 * time, or "Add all": the backend then adds them one by one in the background
 * (several minutes) and notifies the admin when done.
 */
import { useMemo, useState } from 'react'
import { Button } from '../../../components/ui/Button'
import tableStyles from '../../../components/ui/DataTable.module.css'
import { Alert, Card } from '../../../components/ui/Feedback'
import { TextField } from '../../../components/ui/FormField'
import { describeError } from '../../../lib/api/apiError'
import { PROVIDER_LABELS } from '../../jobs/types'
import { type SuggestedBoard, adminApi } from '../api/adminApi'
import { type SyncMessage, describeSyncResult } from '../jobSourceHelpers'
import styles from '../pages/AdminInvitationsPage.module.css'

const GROUP_TITLES: Record<SuggestedBoard['group'], string> = {
  INDIA: 'Based in India or hiring a lot there',
  AI: 'AI companies',
  GLOBAL: 'Other startups and multinationals',
}

interface PopularCompaniesCardProps {
  suggestions: SuggestedBoard[]
  onMessage: (message: SyncMessage | null) => void
  onChanged: () => void
}

export function PopularCompaniesCard({ suggestions, onMessage, onChanged }: PopularCompaniesCardProps) {
  const [filter, setFilter] = useState('')
  const [adding, setAdding] = useState<string | null>(null)
  const [isAddingAll, setIsAddingAll] = useState(false)
  const [addAllStarted, setAddAllStarted] = useState(false)

  const visible = useMemo(() => {
    const needle = filter.trim().toLowerCase()
    return needle ? suggestions.filter((board) => board.company_name.toLowerCase().includes(needle)) : suggestions
  }, [filter, suggestions])

  async function addOne(board: SuggestedBoard) {
    setAdding(board.board_token)
    onMessage(null)
    try {
      const result = await adminApi.addJobSource({
        provider: board.provider,
        board_token: board.board_token,
        company_name: board.company_name,
      })
      onMessage(describeSyncResult(result))
    } catch (error) {
      onMessage({ tone: 'danger', text: `${board.company_name}: ${describeError(error)}` })
    } finally {
      setAdding(null)
      onChanged()
    }
  }

  async function addAll() {
    setIsAddingAll(true)
    onMessage(null)
    try {
      const started = await adminApi.addAllSuggestedJobSources()
      if (started.status === 'started') setAddAllStarted(true)
    } catch (error) {
      onMessage({ tone: 'danger', text: describeError(error) })
    } finally {
      setIsAddingAll(false)
    }
  }

  return (
    <Card
      title="Popular companies"
      description={`${suggestions.length} companies whose public job boards were checked and listing open roles. Adding one reads its jobs straight away.`}
      actions={
        <Button onClick={addAll} isLoading={isAddingAll} disabled={addAllStarted || adding !== null}>
          Add all {suggestions.length}
        </Button>
      }
    >
      {addAllStarted && (
        <Alert tone="info" title="Adding every company in the background">
          This takes several minutes (about 5 seconds per company). Keep using JobPilot; you get a notification when it is
          done. <Button variant="ghost" size="sm" onClick={onChanged}>Refresh the list</Button>
        </Alert>
      )}
      <div className={styles.suggestionFilter}>
        <TextField
          label="Find a company"
          type="search"
          placeholder="e.g. Swiggy"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
        />
      </div>
      {visible.length === 0 && <p className={tableStyles.secondaryText}>No company matches “{filter}”.</p>}
      {/* A long list, so it scrolls in its own box; it takes focus so keyboards can scroll it too. */}
      <div className={styles.suggestionScroller} tabIndex={0} role="region" aria-label="Companies you can add">
        {(Object.keys(GROUP_TITLES) as SuggestedBoard['group'][]).map((group) => {
          const boards = visible.filter((board) => board.group === group)
          if (boards.length === 0) return null
          return (
            <section key={group} className={styles.suggestionGroup} aria-label={GROUP_TITLES[group]}>
              <h3 className={styles.suggestionGroupTitle}>
                {GROUP_TITLES[group]} ({boards.length})
              </h3>
              <ul className={styles.suggestions}>
                {boards.map((board) => (
                  <li key={`${board.provider}:${board.board_token}`} className={styles.suggestion}>
                    <div>
                      <div className={tableStyles.primaryText}>{board.company_name}</div>
                      <div className={tableStyles.secondaryText}>
                        {PROVIDER_LABELS[board.provider]} ·{' '}
                        <a href={board.board_url} target="_blank" rel="noopener noreferrer">
                          {board.board_token}
                        </a>
                      </div>
                    </div>
                    <Button
                      variant="secondary"
                      size="sm"
                      aria-label={`Add ${board.company_name}`}
                      isLoading={adding === board.board_token}
                      disabled={addAllStarted || (adding !== null && adding !== board.board_token)}
                      onClick={() => addOne(board)}
                    >
                      Add
                    </Button>
                  </li>
                ))}
              </ul>
            </section>
          )
        })}
      </div>
    </Card>
  )
}
