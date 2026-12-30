type Props = { label: string; title: string; disabled?: boolean; onClick: () => void };

export default function TrashButton({ label, title, disabled, onClick }: Props) {
  return (
    <button type="button" className="trash" aria-label={label} title={title} disabled={disabled} onClick={onClick}>
      <svg
        aria-hidden="true"
        viewBox="0 0 20 20"
        width="18"
        height="18"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.7"
      >
        <path
          d="M3.5 5.5h13M7 5.5V3.7h6v1.8m2 0-.7 11H5.7L5 5.5m3.2 3v5m3.6-5v5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    </button>
  );
}
