import Link from "next/link";
import styles from "./page.module.css";

export default function Home() {
  return (
    <main className={styles.main}>
      <section className="hero">
        <h1>Your day, tidied</h1>
        <p>Tidy files your tasks so you can get on with them.</p>
        <Link className="button" href="/start">Get started</Link>
      </section>
    </main>
  );
}
