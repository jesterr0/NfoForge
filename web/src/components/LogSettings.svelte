<script lang="ts">
  // The server's logs, and a report to paste when asking for help. Credentials are taken out by the server.
  import { Button, buttonVariants } from '$lib/components/ui/button'
  import { api, type LogFile } from '$lib/api'
  import { size } from '$lib/size'
  import Loader from './Loader.svelte'
  import SettingsCard from './SettingsCard.svelte'

  let { profile }: { profile: string | null } = $props()

  let chosen = $state('')
  let problems = $state(false)
  let report = $state('')
  let error = $state('')
  let said = $state('')
  let busy = $state(false)

  const when = (log: LogFile) => new Date(log.changed * 1000).toLocaleString()

  /** Its lines; one that goes on over more lines (a traceback) keeps its level. */
  function lines(text: string): { text: string; level: string }[] {
    let level = ''
    return text
      .trimEnd()
      .split('\n')
      .map((line) => {
        level = /^\d{4}-\d\d-\d\d [\d:,]+ - ([A-Z]+) - /.exec(line)?.[1] ?? level
        return { text: line, level }
      })
  }
  const bad = (level: string) => ['WARNING', 'ERROR', 'CRITICAL'].includes(level)

  async function makeReport() {
    if (!profile) return
    busy = true
    error = said = ''
    try {
      report = (await api.report(profile)).text
      try {
        await navigator.clipboard.writeText(report)
        said = 'Copied. Read it before you post it.'
      } catch {
        // over plain HTTP from another device there is no clipboard
        said = 'Select it below and copy it. Read it before you post it.'
      }
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }

  const end = (node: HTMLElement) => {
    node.scrollTop = node.scrollHeight
  }
</script>

<div class="space-y-5">
  {#if profile}
    <SettingsCard
      title="Report a problem"
      note="The version, your plugins, the profile's check and the end of the log. Keys, passwords and your home folder are taken out; the names of releases and trackers are not."
    >
      <div class="space-y-3">
        <div class="flex flex-wrap items-center gap-3">
          <Button disabled={busy} onclick={makeReport}>{busy ? 'Putting it together…' : 'Copy a report'}</Button>
          <p class="text-sm text-muted-foreground" role="status">{said}</p>
          {#if error}<p class="text-sm text-destructive" role="alert">{error}</p>{/if}
        </div>
        {#if report}
          <textarea
            readonly
            rows="10"
            aria-label="The report"
            class="w-full rounded-md border border-input bg-transparent p-3 font-mono text-xs"
            value={report}
            onfocus={(e) => e.currentTarget.select()}></textarea>
        {/if}
      </div>
    </SettingsCard>
  {/if}

  <Loader load={api.logs}>
    {#snippet children(logs, reload)}
      {const name = $derived(logs.files.some((f) => f.name === chosen) ? chosen : (logs.files[0]?.name ?? ''))}
      <SettingsCard title="Logs" note="Kept in {logs.folder}">
        {#if name}
          <div class="space-y-3">
            <div class="flex flex-wrap items-center gap-3">
              <select
                aria-label="Log"
                class="min-w-0 flex-1 basis-60 rounded-md border border-input bg-transparent px-2 py-1.5 dark:bg-input/30"
                value={name}
                onchange={(e) => (chosen = e.currentTarget.value)}
              >
                {#each logs.files as log (log.name)}
                  <option value={log.name}>
                    {log.current ? 'Now' : when(log)} · {size(log.size)} · {log.name}
                  </option>
                {/each}
              </select>
              <label class="flex items-center gap-2">
                <input type="checkbox" class="size-4 accent-primary" bind:checked={problems} />Only problems
              </label>
              <Button variant="outline" size="sm" onclick={() => reload(true)}>Refresh</Button>
              <a class={buttonVariants({ variant: 'outline', size: 'sm' })} href={api.logFile(name)} download={name}>
                Download
              </a>
            </div>
            <!-- `logs` is new after a refresh, which reads the log again too -->
            <Loader load={() => (void logs, api.log(name))}>
              {#snippet children(text)}
                {const shown = $derived(lines(text).filter((line) => !problems || bad(line.level)))}
                {#key text}
                  <!-- svelte-ignore a11y_no_noninteractive_tabindex (it scrolls, so it has to be reachable) -->
                  <div
                    {@attach end}
                    class="h-[60vh] overflow-y-auto rounded-md border bg-muted/30 p-3 font-mono text-xs"
                    role="region"
                    aria-label="Lines of the log"
                    tabindex="0"
                  >
                    {#each shown as line, index (index)}
                      <p
                        class={[
                          'break-words whitespace-pre-wrap',
                          line.level === 'WARNING' ? 'text-warning' : bad(line.level) && 'text-destructive',
                        ]}
                      >
                        {line.text}
                      </p>
                    {:else}
                      <p class="text-muted-foreground">{problems ? 'No problems in it.' : 'It is empty.'}</p>
                    {/each}
                  </div>
                {/key}
              {/snippet}
            </Loader>
            <p class="text-xs text-muted-foreground">
              A long log shows its end. <b>Download</b> has all of it, also without credentials.
            </p>
          </div>
        {:else}
          <p class="text-muted-foreground">There are no logs.</p>
        {/if}
      </SettingsCard>
    {/snippet}
  </Loader>
</div>
