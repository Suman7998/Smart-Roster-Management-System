type BrandOption = { id: string; name: string }

type Props = {
  brands: BrandOption[]
  selectedIds: string[]
  onChange: (ids: string[]) => void
}

export default function RosterScopePicker({ brands, selectedIds, onChange }: Props) {
  const label = selectedIds.length === 0 || selectedIds.length === brands.length
    ? 'All active brands'
    : selectedIds.length === 1
      ? brands.find(brand => brand.id === selectedIds[0])?.name || '1 brand selected'
      : `${selectedIds.length} brands selected`

  const toggleBrand = (id: string, checked: boolean) => {
    onChange(checked ? [...new Set([...selectedIds, id])] : selectedIds.filter(selected => selected !== id))
  }

  return <div className="roster-scope-picker">
    <span>Brand scope</span>
    <details>
      <summary aria-label={`Brand scope: ${label}`}>{label}</summary>
      <div className="roster-scope-options">
        <label><input type="checkbox" checked={selectedIds.length === 0} onChange={() => onChange([])} />All active brands</label>
        <div className="roster-scope-option-list">{brands.map(brand => <label key={brand.id}>
          <input type="checkbox" checked={selectedIds.includes(brand.id)} onChange={event => toggleBrand(brand.id, event.target.checked)} />
          {brand.name}
        </label>)}</div>
      </div>
    </details>
    <small>Choose brands to schedule together; leave this set to include all active brands.</small>
  </div>
}
