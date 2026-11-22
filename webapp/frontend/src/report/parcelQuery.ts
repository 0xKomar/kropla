/** Recognise parcel selection while keeping questions about the farm in chat. */
export function parcelQueryFromMessage(message: string, allowName: boolean) {
  const input = message.trim();
  const identifier = input.match(/\b\d{6}_\d\.\d{4}\.(?:[\w/-]+\.)*[\w/-]+/u);
  if (identifier) return identifier[0];
  if (
    !allowName ||
    /^(?:czy|jak\p{L}*|ile|kiedy|co|gdzie|dopłat\p{L}*|doplat\p{L}*|dotac\p{L}*|dofinans\p{L}*|nab[oó]r|wsparcie)\s/iu.test(
      input,
    )
  )
    return null;
  return /^[\p{L}][\p{L}\p{M} .'-]{1,60}\s+\d+[a-zA-Z]?(?:\/\d+)?$/u.test(input)
    ? input
    : null;
}
