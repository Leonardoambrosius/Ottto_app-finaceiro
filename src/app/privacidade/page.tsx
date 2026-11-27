import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Privacidade" };

// RASCUNHO: revisar com um advogado antes do lançamento (LGPD, Lei 13.709/2018).
export default function PrivacidadePage() {
  return (
    <main className="mx-auto flex w-full max-w-[640px] flex-col gap-5 px-5 py-8 text-[16px] leading-relaxed">
      <Link href="/" className="font-bold text-link">← Voltar</Link>
      <h1 className="text-[28px] font-extrabold tracking-tight">Política de privacidade</h1>
      <p className="text-muted">Última atualização: [DATA]. Responsável: [RAZÃO SOCIAL], CNPJ [CNPJ], contato: [E-MAIL DO ENCARREGADO].</p>

      <h2 className="text-xl font-extrabold">O que guardamos</h2>
      <ul className="list-disc pl-5">
        <li>Seu e-mail, para você entrar na conta.</li>
        <li>O que você informa no app: nome, faixa de renda, limite mensal, meta e os gastos e entradas que você anota.</li>
        <li>O histórico das suas conversas com o Otto e as preferências que você pede para ele lembrar (você vê e apaga essas memórias em Ajustes).</li>
      </ul>
      <p>Não pedimos senha de banco, CPF ou dados de cartão.</p>

      <h2 className="text-xl font-extrabold">Para que usamos</h2>
      <p>Só para o Otto funcionar: guardar seus lançamentos, mostrar seus números e responder suas perguntas. Não vendemos seus dados e não usamos para publicidade.</p>

      <h2 className="text-xl font-extrabold">Voz e inteligência artificial</h2>
      <p>
        Quando você fala, o reconhecimento de voz é feito pelo seu navegador (Google no Chrome, Apple no Safari), que transforma o áudio em texto.
        O Otto não grava nem guarda o áudio. O texto da sua fala ou pergunta, o histórico da conversa e os dados que o Otto consulta para responder são enviados à Anthropic
        (empresa do modelo de IA Claude, nos Estados Unidos) só para gerar a resposta.
      </p>

      <h2 className="text-xl font-extrabold">Onde ficam os dados</h2>
      <p>Em um banco de dados na Supabase, protegido para que cada pessoa só acesse os próprios dados. [INFORMAR REGIÃO DO SERVIDOR.]</p>

      <h2 className="text-xl font-extrabold">Seus direitos</h2>
      <p>
        Você pode baixar todos os seus dados e apagar sua conta a qualquer momento em <strong>Ajustes</strong>. Ao apagar, tudo é removido na hora.
        Para outras solicitações, escreva para [E-MAIL DO ENCARREGADO].
      </p>

      <h2 className="text-xl font-extrabold">Aviso importante</h2>
      <p>O Otto dá estimativas educativas para te ajudar a entender seu dinheiro. Não é consultoria financeira, contábil ou de investimentos.</p>
    </main>
  );
}
