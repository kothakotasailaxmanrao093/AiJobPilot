/** Paginated list returned by list endpoints. Mirrors backend `Page[T]`. */
export interface Page<Item> {
  items: Item[]
  total: number
  page: number
  page_size: number
}
