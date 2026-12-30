/**
 * Invite people to JobPilot (the only way to get an account) and manage
 * pending invitations. The invite link is shown once after creating it, so
 * the admin can share it by hand even if the invitation email did not send.
 */
import { Copy, MailPlus } from "lucide-react";
import { type FormEvent, useCallback, useState } from "react";
import { Button } from "../../../components/ui/Button";
import tableStyles from "../../../components/ui/DataTable.module.css";
import { Dialog } from "../../../components/ui/Dialog";
import {
  Alert,
  Badge,
  Card,
  EmptyState,
  PageHeader,
} from "../../../components/ui/Feedback";
import { TextField } from "../../../components/ui/FormField";
import { Pagination } from "../../../components/ui/Pagination";
import { Spinner } from "../../../components/ui/Spinner";
import { describeError } from "../../../lib/api/apiError";
import {
  formatDate,
  formatDateTime,
  humanizeConstant,
} from "../../../lib/formatters";
import { useApiResource } from "../../../lib/hooks/useApiResource";
import styles from "./AdminInvitationsPage.module.css";
import {
  type CreatedInvitation,
  type Invitation,
  type InvitationStatus,
  adminApi,
} from "../api/adminApi";

const PAGE_SIZE = 20;

const STATUS_TONES: Record<
  InvitationStatus,
  "info" | "success" | "neutral" | "danger"
> = {
  PENDING: "info",
  ACCEPTED: "success",
  REVOKED: "neutral",
  EXPIRED: "neutral",
};

export function AdminInvitationsPage() {
  const [page, setPage] = useState(1);
  const [isInviteOpen, setIsInviteOpen] = useState(false);
  const [inviteDialogKey, setInviteDialogKey] = useState(0);
  const [actionMessage, setActionMessage] = useState<{
    tone: "success" | "danger";
    text: string;
  } | null>(null);
  const [busyInvitationId, setBusyInvitationId] = useState<string | null>(null);

  const loadInvitations = useCallback(
    (signal: AbortSignal) =>
      adminApi.listInvitations({ page, pageSize: PAGE_SIZE }, signal),
    [page],
  );
  const invitations = useApiResource(loadInvitations);

  function openInviteDialog() {
    setInviteDialogKey((key) => key + 1);
    setIsInviteOpen(true);
  }

  async function revoke(invitation: Invitation) {
    setBusyInvitationId(invitation.id);
    setActionMessage(null);
    try {
      await adminApi.revokeInvitation(invitation.id);
      setActionMessage({
        tone: "success",
        text: `The invitation for ${invitation.email} was revoked.`,
      });
      invitations.reload();
    } catch (error) {
      setActionMessage({ tone: "danger", text: describeError(error) });
    } finally {
      setBusyInvitationId(null);
    }
  }

  return (
    <>
      <PageHeader
        title="Invitations"
        description="JobPilot is invite-only. Invite someone to let them create an account."
        actions={
          <Button leadingIcon={<MailPlus />} onClick={openInviteDialog}>
            Invite user
          </Button>
        }
      />
      <Card>
        {actionMessage && (
          <Alert tone={actionMessage.tone}>{actionMessage.text}</Alert>
        )}
        {invitations.errorMessage && (
          <Alert tone="danger" title="Could not load invitations">
            {invitations.errorMessage}{" "}
            <Button variant="ghost" size="sm" onClick={invitations.reload}>
              Retry
            </Button>
          </Alert>
        )}

        {invitations.isLoading && !invitations.data ? (
          <div className={tableStyles.loadingRow}>
            <Spinner label="Loading invitations" />
          </div>
        ) : invitations.data && invitations.data.items.length === 0 ? (
          <EmptyState
            icon={<MailPlus />}
            title="No invitations yet"
            description="Invite the first person to JobPilot."
            action={<Button onClick={openInviteDialog}>Invite user</Button>}
          />
        ) : (
          invitations.data && (
            <>
              <div className={tableStyles.wrapper}>
                <table className={tableStyles.table}>
                  <thead>
                    <tr>
                      <th scope="col">Email</th>
                      <th scope="col">Status</th>
                      <th scope="col">Invited</th>
                      <th scope="col">Expires</th>
                      <th scope="col">
                        <span className="visually-hidden">Actions</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {invitations.data.items.map((invitation) => (
                      <tr key={invitation.id}>
                        <td data-label="Email">
                          <div className={tableStyles.primaryText}>
                            {invitation.email}
                          </div>
                        </td>
                        <td data-label="Status">
                          <Badge tone={STATUS_TONES[invitation.status]}>
                            {humanizeConstant(invitation.status)}
                          </Badge>
                        </td>
                        <td data-label="Invited">
                          {formatDateTime(invitation.created_at)}
                        </td>
                        <td data-label="Expires">
                          {invitation.status === "ACCEPTED"
                            ? "—"
                            : formatDate(invitation.expires_at)}
                        </td>
                        <td className={tableStyles.actionsCell}>
                          {invitation.status === "PENDING" && (
                            <Button
                              variant="secondary"
                              size="sm"
                              isLoading={busyInvitationId === invitation.id}
                              onClick={() => revoke(invitation)}
                            >
                              Revoke
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination
                page={page}
                pageSize={PAGE_SIZE}
                total={invitations.data.total}
                onPageChange={setPage}
              />
            </>
          )
        )}
      </Card>

      <InviteUserDialog
        key={inviteDialogKey}
        isOpen={isInviteOpen}
        onClose={() => setIsInviteOpen(false)}
        onInvited={invitations.reload}
      />
    </>
  );
}

interface InviteUserDialogProps {
  isOpen: boolean;
  onClose: () => void;
  onInvited: () => void;
}

function InviteUserDialog({
  isOpen,
  onClose,
  onInvited,
}: InviteUserDialogProps) {
  const [email, setEmail] = useState("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [created, setCreated] = useState<CreatedInvitation | null>(null);
  const [isCopied, setIsCopied] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSubmitting(true);
    setErrorMessage(null);
    try {
      setCreated(await adminApi.createInvitation(email.trim()));
      onInvited();
    } catch (error) {
      setErrorMessage(describeError(error));
    } finally {
      setIsSubmitting(false);
    }
  }

  async function copyLink() {
    if (!created) return;
    try {
      await navigator.clipboard.writeText(created.invite_link);
      setIsCopied(true);
    } catch {
      setErrorMessage(
        "Could not copy automatically. Select the link and copy it.",
      );
    }
  }

  if (created) {
    return (
      <Dialog
        isOpen={isOpen}
        onClose={onClose}
        title="Invitation ready"
        description={`Share this link with ${created.email}. It works once and expires on ${formatDate(created.expires_at)}.`}
        footer={<Button onClick={onClose}>Done</Button>}
      >
        <div className={styles.stack}>
          {created.email_sent ? (
            <Alert tone="success">
              We also emailed the link to {created.email}.
            </Alert>
          ) : (
            <Alert tone="warning">
              The email could not be sent. Copy the link and send it yourself.
            </Alert>
          )}
          {errorMessage && <Alert tone="danger">{errorMessage}</Alert>}
          <TextField
            label="Invite link"
            value={created.invite_link}
            readOnly
            onFocus={(event) => event.target.select()}
          />
          <Button variant="secondary" leadingIcon={<Copy />} onClick={copyLink}>
            {isCopied ? "Copied" : "Copy link"}
          </Button>
        </div>
      </Dialog>
    );
  }

  return (
    <Dialog
      isOpen={isOpen}
      onClose={onClose}
      title="Invite user"
      description="They will get a link to create their account. Inviting the same email again replaces the old link."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="invite-user-form"
            isLoading={isSubmitting}
            disabled={!/^\S+@\S+\.\S+$/.test(email.trim())}
          >
            Create invitation
          </Button>
        </>
      }
    >
      <form
        id="invite-user-form"
        className={styles.stack}
        onSubmit={handleSubmit}
      >
        {errorMessage && <Alert tone="danger">{errorMessage}</Alert>}
        <TextField
          label="Email"
          type="email"
          inputMode="email"
          autoComplete="off"
          required
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
      </form>
    </Dialog>
  );
}
