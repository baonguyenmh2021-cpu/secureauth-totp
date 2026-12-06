import { QrCode, ShieldAlert } from 'lucide-react'

interface QRCodeDisplayProps {
  dataUrl: string
  expiresIn: number | null
}

export function QRCodeDisplay({ dataUrl, expiresIn }: QRCodeDisplayProps) {
  return (
    <section className="qr-panel" aria-labelledby="qr-panel-title">
      <div className="section-heading">
        <span className="section-icon"><QrCode size={19} /></span>
        <div>
          <h3 id="qr-panel-title">Quét mã QR bằng Authenticator</h3>
          <p>Mã QR chỉ được giữ trong bộ nhớ của trang hiện tại.</p>
        </div>
      </div>
      <img className="totp-qr-image" src={dataUrl} alt="Mã QR thiết lập xác thực TOTP" referrerPolicy="no-referrer" draggable={false} />
      <div className="qr-warning">
        <ShieldAlert size={17} />
        <span>Không chia sẻ, chụp màn hình hoặc gửi mã QR này cho người khác.</span>
      </div>
      <p className="qr-expiry">{expiresIn === null ? 'Đang kiểm tra thời hạn...' : expiresIn > 0 ? `Mã QR hết hạn sau ${expiresIn} giây.` : 'Mã QR đã hết hạn.'}</p>
    </section>
  )
}
