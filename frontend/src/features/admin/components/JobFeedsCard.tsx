/**
 * Job feeds: jobs from many companies at once, through official APIs.
 * Himalayas and Jobicy (remote jobs) need no key; Adzuna needs a free key in
 * the backend settings, and this card says how to get one when it is missing.
 */
import { useState } from 'react'
import { Button } from '../../../components/ui/Button'
import tableStyles from '../../../components/ui/DataTable.module.css'
import { Badge, Card } from '../../../components/ui/Feedback'
import { describeError } from '../../../lib/api/apiError'
import type { FeedProvider } from '../../jobs/types'
import { type JobFeed, adminApi } from '../api/adminApi'
import { type SyncMessage, describeSyncResult } from '../jobSourceHelpers'
import styles from '../pages/AdminInvitationsPage.module.css'

interface JobFeedsCardProps {
  feeds: JobFeed[]
  onMessage: (message: SyncMessage | null) => void
  onChanged: () => void
}

const FEED_DESCRIPTIONS: Record<FeedProvider, string> = {
  ADZUNA: 'Searches many job sites for the job titles and places your users want.',
  HIMALAYAS: 'Remote jobs open to people in India, searched with the job titles your users want. Free, no key.',
  JOBICY: 'Remote jobs open to people in India, Asia-Pacific or anywhere, from the last 7 days. Free, no key.',
}

export function JobFeedsCard({ feeds, onMessage, onChanged }: JobFeedsCardProps) {
  const [busy, setBusy] = useState(false)

  async function turnOn(feed: JobFeed) {
    setBusy(true)
    onMessage(null)
    try {
      const result = await adminApi.addJobSource({
        provider: feed.provider,
        board_token: feed.country,
        company_name: feed.name,
      })
      onMessage(describeSyncResult(result))
    } catch (error) {
      onMessage({ tone: 'danger', text: describeError(error) })
    } finally {
      setBusy(false)
      onChanged()
    }
  }

  return (
    <Card
      title="Job feeds"
      description="Jobs from many companies at once. Searches use the job titles in your users' job preferences, so ask them to fill those in."
    >
      <ul className={styles.feedList}>
        {feeds.map((feed) => (
          <li key={feed.provider} className={styles.feed}>
            <div>
              <div className={tableStyles.primaryText}>
                {feed.name}{' '}
                {feed.source_id ? (
                  <Badge tone="success">On</Badge>
                ) : feed.configured ? (
                  <Badge>Ready</Badge>
                ) : (
                  <Badge tone="warning">Needs a key</Badge>
                )}
              </div>
              {feed.source_id ? (
                <p className={tableStyles.secondaryText}>
                  {FEED_DESCRIPTIONS[feed.provider]} Read with every sync; its jobs are listed above with the other
                  sources.
                </p>
              ) : feed.configured ? (
                <p className={tableStyles.secondaryText}>{FEED_DESCRIPTIONS[feed.provider]}</p>
              ) : (
                <p className={tableStyles.secondaryText}>
                  Get a free key at{' '}
                  <a href="https://developer.adzuna.com/" target="_blank" rel="noopener noreferrer">
                    developer.adzuna.com
                  </a>
                  , put its Application ID and Key in <code>ADZUNA_APP_ID</code> and <code>ADZUNA_APP_KEY</code> in the
                  API settings (backend/.env locally, Environment on Render), and restart the API.
                </p>
              )}
            </div>
            {!feed.source_id && feed.configured && (
              <Button variant="secondary" size="sm" isLoading={busy} onClick={() => turnOn(feed)}>
                Turn on
              </Button>
            )}
          </li>
        ))}
      </ul>
    </Card>
  )
}
