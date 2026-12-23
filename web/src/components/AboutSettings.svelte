<script lang="ts">
  // The version, where help is, and whose data the titles and episodes are.
  import { api } from '$lib/api'
  import tmdb from '../assets/tmdb.png'
  import tvdb from '../assets/tvdb.png'
  import Loader from './Loader.svelte'
  import SettingsCard from './SettingsCard.svelte'
</script>

{#snippet link(url: string, text: string)}
  <a class="text-primary underline underline-offset-2" href={url} target="_blank" rel="noopener noreferrer">{text}</a>
{/snippet}

<SettingsCard title="NfoForge">
  <div class="space-y-2">
    <Loader load={() => api.health()}>
      {#snippet children(health)}<p>Version {health.version}</p>{/snippet}
    </Loader>
    <p>
      {@render link('https://jesterr0.github.io/NfoForge/', 'Documentation')} ·
      {@render link('https://github.com/jesterr0/NfoForge', 'Source and issues')} ·
      {@render link('https://github.com/jesterr0/NfoForge/releases', 'Releases')}
    </p>
  </div>
</SettingsCard>

<SettingsCard title="Where titles and episodes come from">
  <ul class="space-y-4">
    <li class="flex items-center gap-4">
      <span class="grid w-24 shrink-0 place-items-center rounded-md bg-[#0d253f] p-2">
        <img src={tmdb} alt="TMDB" class="max-h-12 max-w-full" />
      </span>
      <p>
        Metadata provided by {@render link('https://www.themoviedb.org/', 'TMDB')}. This product uses the TMDB API but
        is not endorsed or certified by TMDB.
      </p>
    </li>
    <li class="flex items-center gap-4">
      <span class="grid w-24 shrink-0 place-items-center rounded-md bg-[#dfe5ea] p-2">
        <img src={tvdb} alt="TheTVDB" class="max-h-12 max-w-full" />
      </span>
      <p>
        Metadata provided by {@render link('https://www.thetvdb.com/', 'TheTVDB')}. Please consider adding missing
        information or {@render link('https://thetvdb.com/subscribe', 'subscribing')}.
      </p>
    </li>
  </ul>
</SettingsCard>
