export type LookupRequest = {
  name?: string | null
  email?: string | null
  company?: string | null
  city?: string | null
  role?: string | null
  github_url?: string | null
  linkedin_url?: string | null
  portfolio_url?: string | null
}

export type Candidate = {
  id: string
  name: string
  headline?: string | null
  location?: string | null
  linkedin_url?: string | null
  github_url?: string | null
  portfolio_url?: string | null
  linkedin_github?: string | null
  why: string
  experience?: Experience[]
  education?: Education[]
  photo_url?: string | null
  from_link?: boolean
  email_match?: boolean
  pinned: boolean
}

export type Sourced = { value: string; source_url: string }

export type Experience = {
  title: string
  company: string
  start: string | null
  end: string | null
  description: string | null
  source_url: string
}

export type Education = {
  school: string
  degree: string | null
  start: string | null
  end: string | null
  source_url: string
}

export type GitHubStats = {
  username: string
  url: string
  public_repos: number
  followers: number
  total_stars: number
  top_languages: string[]
  confirmed_by: 'you-provided' | 'picked' | 'self-linked' | 'links-back' | 'same-email' | 'verified'
  source_url: string
  also: string[]
}

export type PossibleLinkedIn = { url: string; name: string; headline?: string | null; photo_url?: string | null; clues: string[] }

export type PossibleGitHub = {
  username: string
  url: string
  public_repos: number
  updated_at: string | null
  clues: string[]
}

export type Project = {
  name: string
  description: string | null
  languages: string[]
  stars: number
  url: string
  updated_at: string
}

export type OtherLink = {
  platform: string
  url: string
  confirmed_by: 'self-linked' | 'search-match'
  source_url: string
}

export type Point = {
  text: string
  evidence: string
  source_url: string
}

export type Analysis = {
  level: 'Beginner' | 'Intermediate' | 'Advanced'
  level_reason: string
  strengths: Point[]
  gaps: Point[]
  unclear: string[]
  pitch_areas: string[]
}

export type Profile = {
  name: string
  photo_url?: string | null
  headline: Sourced | null
  location: Sourced | null
  email: Sourced | null
  email_provided?: string | null
  phone: Sourced | null
  summary: string | null
  analysis: Analysis | null
  linkedin_url: string | null
  github_url: string | null
  portfolio_url: string | null
  experience: Experience[]
  education: Education[]
  skills: Sourced[]
  github: GitHubStats | null
  possible_github?: PossibleGitHub[]
  linkedin_via?: string | null
  possible_linkedin?: PossibleLinkedIn[]
  hidden_github?: string[]
  projects: Project[]
  other_links: OtherLink[]
  sources: string[]
  notes: string[]
}

export type StepKey = 'github' | 'linkedin' | 'portfolio' | 'links' | 'summary'

export type Step = {
  key: StepKey
  label: string
  state: 'pending' | 'running' | 'done' | 'skipped'
  note: string | null
}

export type Job = {
  id: string
  status: 'running' | 'done' | 'error'
  steps: Step[]
  profile?: Profile | null
  error?: string | null
}

export type SavedProfile = { searchId: string; key: string }

export type SearchEntry = { id: string; label: string; created_at: string; profiles: { key: string; name: string }[] }

export type SearchDetail = Omit<SearchEntry, 'profiles'> & { profiles: { key: string; profile: Profile }[] }

export type Pin = { id: string; key: string; name: string; note: string; created_at: string }

export type PinDetail = Pin & { profile: Profile }
