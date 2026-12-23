export function gerarPayloadPix({ chave, nome, cidade, valor }) {
  const format = (id, value) => {
    const size = value.length.toString().padStart(2, "0");
    return `${id}${size}${value}`;
  };

  let payload =
    format("00", "01") +
    format("26", format("00", "BR.GOV.BCB.PIX") + format("01", chave.trim())) +
    format("52", "0000") +
    format("53", "986");

  if (valor && valor > 0) payload += format("54", Number(valor).toFixed(2));

  payload +=
    format("58", "BR") +
    format("59", nome.substring(0, 25).toUpperCase()) +
    format("60", cidade.substring(0, 15).toUpperCase()) +
    format("62", format("05", "***"));

  const payloadFinal = payload + "6304";
  return payloadFinal + crc16(payloadFinal);
}

function crc16(str) {
  let crc = 0xffff;
  for (let i = 0; i < str.length; i++) {
    crc ^= str.charCodeAt(i) << 8;
    for (let j = 0; j < 8; j++) {
      crc = crc & 0x8000 ? (crc << 1) ^ 0x1021 : crc << 1;
    }
  }
  return (crc & 0xffff).toString(16).toUpperCase().padStart(4, "0");
}
