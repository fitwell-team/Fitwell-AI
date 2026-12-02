export default function RoomPage() {
  return (
    <section className="studio-frame">
      <div className="label">Room photo to 3D</div>
      <h1>Every surface, a new finish.</h1>
      <p className="status">
        Click a surface to see what it is made of, similar materials and their passports, then try a new
        material. Light and shadow from the photo are kept.
      </p>
      <iframe title="Fitwell Room 3D" src="/room3d-demo/viewer/index.html?room=living_room" allow="fullscreen; geolocation" />
    </section>
  );
}
