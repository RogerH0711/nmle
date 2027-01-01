import logo from './logo-hearts.svg'

/** 左上角的標誌和網站名稱。有 onHome 時可以點；模擬考作答中、題庫載入失敗時只顯示，不能點 */
export function Brand({ onHome, hint }: { onHome?: () => void; hint?: string }) {
  const content = (
    <>
      <img src={logo} alt="" width={24} height={24} />
      醫師一階攻略
    </>
  )
  return (
    <h1>
      {onHome ? (
        <button className="brand home" onClick={onHome} title={hint}>
          {content}
        </button>
      ) : (
        <span className="brand">{content}</span>
      )}
    </h1>
  )
}
