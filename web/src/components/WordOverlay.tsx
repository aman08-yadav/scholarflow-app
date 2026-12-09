import type { Word } from "../lib/api";

type Props = {
  words: Word[];
  pageWidth: number;
  pageHeight: number;
  show: boolean;
};

/** Word boxes are stored in original pixel coordinates, so they are laid out
 *  as percentages and stay aligned at every viewport width. */
export default function WordOverlay({ words, pageWidth, pageHeight, show }: Props) {
  if (!show || pageWidth === 0 || pageHeight === 0) return null;

  return (
    <div className="pointer-events-none absolute inset-0" aria-hidden="true" data-testid="word-overlay">
      {words.map((word, index) => (
        <span
          key={`${word.page}-${index}-${word.x}-${word.y}`}
          data-testid="word-box"
          className="absolute rounded-[2px] border border-vermilion/70 bg-vermilion/10"
          style={{
            left: `${(word.x / pageWidth) * 100}%`,
            top: `${(word.y / pageHeight) * 100}%`,
            width: `${(word.w / pageWidth) * 100}%`,
            height: `${(word.h / pageHeight) * 100}%`,
          }}
        />
      ))}
    </div>
  );
}
