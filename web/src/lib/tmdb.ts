/** A title's page on TMDB. It says which it is too: a movie and a series can have the same number. */
export const tmdbPage = (id: string, movie: boolean) => `https://www.themoviedb.org/${movie ? 'movie' : 'tv'}/${id}`
